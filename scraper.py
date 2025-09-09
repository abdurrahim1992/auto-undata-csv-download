import os
import time
import logging
import platform
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException, StaleElementReferenceException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class UNDataScraper:
    def __init__(self, target_datasets=None):
        """
        Initialize the scraper with optional target datasets
        :param target_datasets: List of dataset names to download. If None, all datasets will be processed.
        """
        self.base_url = "http://data.un.org"
        self.explorer_url = f"{self.base_url}/Explorer.aspx"
        self.download_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")
        self.target_datasets = target_datasets
        logger.info(f"Download directory set to: {self.download_dir}")
        if target_datasets:
            logger.info(f"Target datasets: {', '.join(target_datasets)}")
        self.setup_browser()

    def setup_browser(self):
        """Set up Chrome browser with custom download directory"""
        try:
            logger.info("Setting up Chrome browser...")
            chrome_options = Options()
            
            # Set download preferences
            prefs = {
                "download.default_directory": self.download_dir,
                "download.prompt_for_download": False,
                "download.directory_upgrade": True,
                "safebrowsing.enabled": True
            }
            chrome_options.add_experimental_option("prefs", prefs)
            
            # Add debugging options
            chrome_options.add_argument("--verbose")
            chrome_options.add_argument("--log-level=0")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            
            # Handle Windows-specific setup
            if platform.system() == 'Windows':
                chrome_options.add_argument("--disable-gpu")
                chrome_options.add_argument("--disable-software-rasterizer")
            
            # Use local ChromeDriver
            chromedriver_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chromedriver.exe")
            if not os.path.exists(chromedriver_path):
                logger.error(f"ChromeDriver not found at: {chromedriver_path}")
                logger.error("Please download ChromeDriver and place it in the script directory")
                raise FileNotFoundError("ChromeDriver not found")
                
            logger.info(f"Using ChromeDriver at: {chromedriver_path}")
            service = Service(executable_path=chromedriver_path)
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.wait = WebDriverWait(self.driver, 20)
            logger.info("Chrome browser setup completed successfully")
            
        except Exception as e:
            logger.error(f"Error setting up browser: {str(e)}")
            raise

    def create_download_directory(self):
        """Create downloads directory if it doesn't exist"""
        try:
            if not os.path.exists(self.download_dir):
                os.makedirs(self.download_dir)
                logger.info(f"Created download directory: {self.download_dir}")
            else:
                logger.info(f"Download directory already exists: {self.download_dir}")
        except Exception as e:
            logger.error(f"Error creating download directory: {str(e)}")
            raise

    def has_unexpanded_plus_signs(self, element):
        """Check if there are any unexpanded plus signs in the element"""
        try:
            plus_signs = element.find_elements(By.CSS_SELECTOR, ".ygtvtp a.ygtvspacer")
            return len(plus_signs) > 0
        except Exception:
            return False

    def should_expand_node(self, element):
        """
        Check if a node should be expanded based on target datasets
        """
        if not self.target_datasets:
            return True
            
        try:
            # Get the text content of the node and its children
            node_text = element.text.strip()
            
            # Check if this is a target parent dataset
            for dataset in self.target_datasets:
                if dataset in node_text:
                    logger.info(f"Found parent dataset: {dataset}")
                    return True
                    
            # Also check if this node is under a parent dataset
            try:
                parent_path = element.find_elements(By.XPATH, "ancestor::tr")
                for parent in parent_path:
                    parent_text = parent.text.strip()
                    if any(dataset in parent_text for dataset in self.target_datasets):
                        return True
            except:
                pass
                
            return False
        except Exception as e:
            logger.warning(f"Error checking node relevance: {str(e)}")
            return False

    def expand_tree_node(self, element, depth=0, max_depth=5):
        """
        Recursively expand a tree node by clicking plus signs
        :param element: The element to expand
        :param depth: Current recursion depth
        :param max_depth: Maximum recursion depth to prevent infinite loops
        """
        try:
            if depth >= max_depth:
                logger.warning(f"Maximum recursion depth {max_depth} reached")
                return

            # Find all plus signs in the current element
            plus_signs = element.find_elements(By.CSS_SELECTOR, ".ygtvtp a.ygtvspacer")
            if not plus_signs:
                return

            logger.info(f"Found {len(plus_signs)} plus signs at depth {depth}")
            expanded_count = 0

            for plus_sign in plus_signs:
                try:
                    # Get the parent node's text to check if it's relevant
                    parent_cell = plus_sign.find_element(By.XPATH, "./ancestor::td[contains(@class, 'ygtvtp')]")
                    parent_row = parent_cell.find_element(By.XPATH, "./ancestor::tr")

                    # Only expand if the node might contain target datasets
                    if not self.should_expand_node(parent_row):
                        continue

                    # Scroll the plus sign into view
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", plus_sign)
                    time.sleep(1)  # Wait for scroll to complete

                    # Click the plus sign
                    plus_sign.click()
                    expanded_count += 1
                    logger.info(f"Expanded node {expanded_count} at depth {depth}")
                    time.sleep(2)  # Wait for expansion

                    # After expanding, get the newly expanded content
                    try:
                        # Get all child rows that were just expanded
                        child_rows = parent_row.find_elements(By.XPATH, "following-sibling::tr[.//td[contains(@class, 'ygtvdepthcell')]]")
                        
                        # Process each child row recursively
                        for child_row in child_rows:
                            # Check if this child has its own plus sign
                            child_plus_signs = child_row.find_elements(By.CSS_SELECTOR, ".ygtvtp a.ygtvspacer")
                            if child_plus_signs and self.should_expand_node(child_row):
                                # Recursively expand this child's tree
                                self.expand_tree_node(child_row, depth + 1, max_depth)

                    except StaleElementReferenceException:
                        # If elements become stale, refresh the main element and continue
                        logger.warning("Elements became stale, refreshing view")
                        element = self.wait.until(
                            EC.presence_of_element_located((By.ID, "marts"))
                        )
                        continue

                except (ElementClickInterceptedException, NoSuchElementException) as e:
                    logger.warning(f"Could not click plus sign at depth {depth}: {str(e)}")
                    continue

            if expanded_count == 0:
                logger.info(f"No relevant nodes were expanded at depth {depth}")

        except Exception as e:
            logger.warning(f"Error expanding tree node at depth {depth}: {str(e)}")

    def get_parent_text(self, element):
        """Get the text of all parent nodes"""
        try:
            parent_texts = []
            parent_path = element.find_elements(By.XPATH, "ancestor::tr")
            for parent in parent_path:
                try:
                    parent_text = parent.text.strip()
                    if parent_text:
                        parent_texts.append(parent_text)
                except:
                    continue
            return " > ".join(parent_texts)
        except:
            return ""

    def expand_all_plus_signs(self, element, target):
        """Expand all plus signs under an element"""
        try:
            # First find and expand the target dataset's plus sign
            plus_sign = element.find_element(
                By.XPATH,
                f".//td[contains(@class, 'ygtvcell')]//span[@class='martName'][contains(text(), '{target}')]/../../../td[contains(@class, 'ygtvcell')]//a[@href='#' and @class='ygtvspacer']"
            )
            
            try:
                if plus_sign.is_displayed():
                    logger.info(f"Found plus sign for {target}, clicking...")
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", plus_sign)
                    time.sleep(1)
                    plus_sign.click()
                    time.sleep(2)
                    
                    # Find the children container that belongs to the target parent
                    parent_row = plus_sign.find_element(By.XPATH, "./ancestor::div[contains(@class, 'ygtvitem')]")
                    parent_id = parent_row.get_attribute('id')
                    
                    if parent_id:
                        # Find the specific children container for this parent
                        children_container = element.find_element(
                            By.XPATH,
                            f".//div[@class='ygtvchildren'][@id='ygtvc{parent_id.replace('ygtv', '')}']")
                        
                        if children_container:
                            # Find all child items that have plus signs (both ygtvtp and ygtvlp classes)
                            child_items = children_container.find_elements(
                                By.XPATH,
                                ".//div[contains(@class, 'ygtvitem')]//td[contains(@class, 'ygtv') and (contains(@class, 'tp') or contains(@class, 'lp'))]//a[@href='#' and @class='ygtvspacer']"
                            )
                            
                            for child_plus in child_items:
                                try:
                                    if child_plus.is_displayed():
                                        # Get the node text using the correct class structure
                                        node_text = child_plus.find_element(
                                            By.XPATH,
                                            "./ancestor::tr//td[contains(@class, 'ygtvcontent')]//span[@class='node']"
                                        ).text.strip()
                                        
                                        logger.info(f"Found child node under {target}: {node_text}")
                                        self.driver.execute_script("arguments[0].scrollIntoView(true);", child_plus)
                                        time.sleep(1)
                                        child_plus.click()
                                        time.sleep(2)
                                except Exception as e:
                                    logger.warning(f"Error expanding child node: {str(e)}")
                                    continue
                        
            except Exception as e:
                logger.warning(f"Error clicking plus sign for {target}: {str(e)}")
                
        except Exception as e:
            logger.warning(f"Error expanding plus signs: {str(e)}")
            
    def get_dataset_list(self):
        """Get list of all datasets from the main page"""
        try:
            logger.info(f"Navigating to {self.explorer_url}")
            self.driver.get(self.explorer_url)
            time.sleep(5)  # Wait for page to load completely
            
            # Find the root element containing all datasets
            root_element = self.wait.until(
                EC.presence_of_element_located((By.ID, "marts"))
            )
            
            # Initialize list to store all dataset hrefs
            all_datasets = []
            processed_hrefs = set()  # Keep track of processed hrefs
            
            def collect_view_data_hrefs(element):
                """Collect all View data hrefs under an element"""
                try:
                    # Updated XPath to match the actual HTML structure
                    view_data_links = element.find_elements(
                        By.XPATH,
                        ".//a[contains(@href, 'Data.aspx') and contains(@title, 'View data')]"
                    )
                    
                    logger.info(f"Found {len(view_data_links)} View data links")
                    
                    # Process each View data link
                    for link in view_data_links:
                        try:
                            # Get href
                            href = link.get_attribute('href')
                            if not href or href in processed_hrefs:
                                continue
                                
                            processed_hrefs.add(href)  # Mark this href as processed
                            print(f"Found href: {href}")  # Print the raw href
                            logger.info(f"Found href: {href}")  # Also log it
                            
                            # Get the parent span for dataset name
                            name_span = link.find_element(
                                By.XPATH,
                                "./ancestor::span[contains(@class, 'ygtvlabel')]//span[@class='node']"
                            )
                            name = name_span.text.strip()
                            
                            # Get full path including parent names
                            cell = link.find_element(By.XPATH, "./ancestor::td[contains(@class, 'ygtvcell')]")
                            parent_mart = cell.find_element(By.XPATH, "//span[@class='martName']").text.strip()
                            path = f"{parent_mart} > {name}"
                            
                            # Construct full URL if needed
                            url = href if href.startswith('http') else f"{self.base_url}/{href}"
                            print(f"Full URL: {url}")  # Print the full URL
                            logger.info(f"Full URL: {url}")  # Also log it
                            
                            dataset = {
                                'name': name,
                                'path': path,
                                'url': url
                            }
                            all_datasets.append(dataset)
                            logger.info(f"Found dataset: {path}")
                            
                        except Exception as e:
                            logger.warning(f"Error processing View data link: {str(e)}")
                            continue
                        
                except Exception as e:
                    logger.warning(f"Error collecting hrefs from element: {str(e)}")
            
            # For each target dataset, find its element and collect all hrefs
            for target in self.target_datasets:
                logger.info(f"Looking for parent dataset: {target}")
                try:
                    # Find the parent element using martName class
                    parent_elements = self.driver.find_elements(
                        By.XPATH,
                        f"//span[@class='martName'][contains(text(), '{target}')]"
                    )
                    
                    logger.info(f"Found {len(parent_elements)} potential parent elements for {target}")
                    
                    found_target = False
                    for parent_element in parent_elements:
                        if target.lower() in parent_element.text.lower():
                            logger.info(f"Found parent element: {parent_element.text}")
                            # Get the containing ygtvitem div
                            parent_div = parent_element.find_element(By.XPATH, "./ancestor::div[contains(@class, 'ygtvitem')]")
                            logger.info(f"Found parent div, expanding plus sign for {target}...")
                            
                            # Expand plus sign for target dataset
                            self.expand_all_plus_signs(parent_div, target)
                            
                            # Then collect all hrefs
                            logger.info(f"Collecting all View data hrefs for {target}...")
                            collect_view_data_hrefs(parent_div)
                            found_target = True
                            break  # Break only the inner loop for this specific target
                            
                    if not found_target:
                        logger.warning(f"Could not find matching element for target: {target}")
                            
                except Exception as e:
                    logger.error(f"Error processing parent dataset {target}: {str(e)}")
                    continue  # Continue to next target dataset even if this one fails
            
            logger.info(f"Found total of {len(all_datasets)} datasets across all target datasets")
            return all_datasets
            
        except Exception as e:
            logger.error(f"Error getting dataset list: {str(e)}")
            raise

    def download_dataset(self, dataset):
        """Download file for a specific dataset while preserving original format"""
        try:
            logger.info(f"Processing dataset: {dataset['path']}")
            
            # Navigate to the dataset page
            logger.info(f"Opening URL: {dataset['url']}")
            self.driver.get(dataset['url'])
            time.sleep(3)  # Wait for page load
            
            # Click the main download button to trigger popup
            download_btn = self.wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//a[contains(@onclick, 'ShowDynamicDownloadPopup') and contains(@title, 'Download this view')]")
                )
            )
            download_btn.click()
            time.sleep(2)  # Wait for popup
            
            # Now click the comma-delimited option in the popup
            comma_link = self.wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//a[contains(@title, 'Download data with values separated by a comma')]")
                )
            )
            comma_link.click()
            time.sleep(5)  # Wait for download
            
            # Find and rename the downloaded file while preserving extension
            latest_file = max(
                [os.path.join(self.download_dir, f) for f in os.listdir(self.download_dir)],
                key=os.path.getctime
            )
            
            # Clean up dataset name for filename
            clean_name = ''.join(c if c.isalnum() or c in (' ', '_') else '_' for c in dataset['path'])
            
            # Get original file extension
            _, original_ext = os.path.splitext(latest_file)
            new_filename = os.path.join(self.download_dir, f"{clean_name}{original_ext}")
            
            os.rename(latest_file, new_filename)
            logger.info(f"Successfully downloaded and renamed dataset: {dataset['path']} (kept {original_ext} format)")
            
        except Exception as e:
            logger.error(f"Error downloading dataset {dataset['path']}: {str(e)}")
            raise
            
            # Look for the download link with exact matching
            download_link = self.wait.until(
                EC.presence_of_element_located((
                    By.XPATH,
                    "//a[@onclick[contains(., 'DocumentDownloadHandler.ashx')] and @title='Download the table presentation']"
                ))
            )
            
            # Click the download link
            logger.info("Clicking download link")
            download_link.click()
            time.sleep(5)  # Wait for download to start
            
            logger.info(f"Successfully initiated download for dataset: {dataset['name']}")
            
        except Exception as e:
            logger.error(f"Error downloading dataset {dataset['name']}: {str(e)}")
            
        # Return to main page
        self.driver.get(self.explorer_url)
        time.sleep(3)

    def run(self):
        """Main function to run the scraper"""
        try:
            logger.info("Starting UN Data scraper...")
            self.create_download_directory()
            datasets = self.get_dataset_list()
            
            if not datasets:
                logger.warning("No matching datasets found")
                return
                
            logger.info(f"Found {len(datasets)} datasets to download")
            for dataset in datasets:
                logger.info(f"Downloading dataset: {dataset['name']}")
                self.download_dataset(dataset)
                time.sleep(2)  # Wait between downloads
                
        except Exception as e:
            logger.error(f"Error running scraper: {str(e)}")
        finally:
            logger.info("Closing browser...")
            self.driver.quit()

if __name__ == "__main__":
    # Specify parent datasets to download all their children
    target_datasets = [
        "Commodity Trade Statistics Database"
    ]
    scraper = UNDataScraper(target_datasets=target_datasets)
    scraper.run()
