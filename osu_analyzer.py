import os
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime, timezone, timedelta
import re 
import math 


from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException


from bs4 import BeautifulSoup

# --- Configuration ---
USER_ID_INPUT = "" 
CHROMEDRIVER_PATH = None # set automatically 

# --- Auto-detect Chromedriver Path ---
script_dir = os.path.dirname(os.path.realpath(__file__))
driver_executable = "chromedriver.exe" if os.name == 'nt' else "chromedriver"
CHROMEDRIVER_PATH = os.path.join(script_dir, driver_executable)

if not os.path.exists(CHROMEDRIVER_PATH):
    print(f"Error: Chromedriver not found at expected path: {CHROMEDRIVER_PATH}")
    print("Please download the correct chromedriver for your Chrome version and OS")
    print("and place it in the same directory as this script.")
    if not CHROMEDRIVER_PATH or not os.path.exists(CHROMEDRIVER_PATH):
         exit("Exiting: Chromedriver path not configured correctly.")


try:
    local_offset_seconds = datetime.now(timezone.utc).astimezone().utcoffset().total_seconds()
    utc_offset_hours = local_offset_seconds / 3600
    print(f"Detected local timezone offset: UTC{int(utc_offset_hours):+}")
except Exception as e:
    print(f"Warning: Could not automatically detect timezone. Using UTC+0. Error: {e}")
    utc_offset_hours = 0


def setup_driver(driver_path):
    
    options = webdriver.ChromeOptions()
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    
    options.add_argument("--log-level=3")
    try:
        service = webdriver.chrome.service.Service(executable_path=driver_path)
        driver = webdriver.Chrome(service=service, options=options)
        driver.implicitly_wait(2)
        return driver
    except Exception as e:
        print(f"Error setting up WebDriver: {e}")
        print(f"Using driver path: {driver_path}")
        return None

def click_all_show_more(driver, container_selector_tuple):
    
    print(f"Attempting to click all 'Show More' within container: {container_selector_tuple}")
    show_more_selector_css = "button.show-more-link.show-more-link--profile-page"

    attempts = 0
    max_attempts = 20 # Increased max attempts slightly due to scrolling/waiting

    
    try:
        main_container = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located(container_selector_tuple)
        )
        print("Scrolling main container into view...")
        driver.execute_script("arguments[0].scrollIntoView({block: 'start'});", main_container)
        time.sleep(1) # Pause after initial scroll
    except TimeoutException:
        print("Error: Could not find or scroll to the main container.")
        return 

    
    while attempts < max_attempts:
        clicked_one_in_pass = False
        print(f"\n--- Click Pass #{attempts + 1} ---")

      
        print("Scrolling down slightly...")
        driver.execute_script("window.scrollBy(0, 400);") 
        time.sleep(1.0) 

        try:
            
            main_container = driver.find_element(*container_selector_tuple)

            
            wait_time_for_button = 3 
            try:
                WebDriverWait(main_container, wait_time_for_button).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, show_more_selector_css))
                )
                print(f"Button presence confirmed after wait.")
            except TimeoutException:
               
                print(f"No new button appeared immediately after scroll (within {wait_time_for_button}s).")
                pass 

            
            show_more_buttons = main_container.find_elements(By.CSS_SELECTOR, show_more_selector_css)
            print(f"Found {len(show_more_buttons)} potential 'Show More' button elements in this pass.")

            if not show_more_buttons:
                print("Button list is empty. Assuming all loaded or no more buttons exist.")
                break 

            # Try clicking the first 
            button_clicked_this_iteration = False
            for button_index, button in enumerate(show_more_buttons):
                try:
                    
                    if button.is_displayed() and button.is_enabled():
                        print(f"Attempting to click visible button #{button_index + 1}...")
                        
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
                        time.sleep(0.7) # Increased pause after scroll to button

                        # wait for button to be clickable
                        clickable_button = WebDriverWait(driver, 5).until(EC.element_to_be_clickable(button))
                        clickable_button.click()
                        # driver.execute_script("arguments[0].click();", button) 

                        print("Successfully clicked a 'Show More' button.")
                        clicked_one_in_pass = True
                        button_clicked_this_iteration = True
                        time.sleep(2.5) # content load
                        break 
                    # else:
                        # print(f"Button #{button_index + 1} found but not displayed/enabled.")

                except Exception as click_err:
                    print(f"Could not click button instance #{button_index + 1}: {click_err}. Trying next.")
                    

            
            if not button_clicked_this_iteration and show_more_buttons:
                 print("Found button elements but none were clickable/visible this pass. Assuming done.")
                 break

        except NoSuchElementException:
            print("Container element lost during click loop.")
            break 
        except Exception as e:
            print(f"An unexpected error occurred during click loop: {e}")
            break 

        if not clicked_one_in_pass:
            
            print("Completed a pass without clicking any button. Exiting loop.")
            break

        attempts += 1

    
    if attempts >= max_attempts:
        print("Reached max attempts for clicking 'Show More'.")
    else:
        print("Finished clicking 'Show More' buttons.")


def enhance_df(df):
    """Adds time columns and cleans PP column for a DataFrame."""
    if not df.empty:
        
        if 'Timestamp' not in df.columns:
            print("Warning: Timestamp column missing in DataFrame for enhancement.")
            return df 
        df['Timestamp'] = pd.to_datetime(df['Timestamp'], errors='coerce')
        df.dropna(subset=['Timestamp'], inplace=True) 

        if df.empty: 
             return pd.DataFrame()

        df['Hour'] = df['Timestamp'].dt.hour
        df['DayOfWeek'] = df['Timestamp'].dt.dayofweek
        df['DayName'] = df['Timestamp'].dt.strftime('%A')

        
        if 'PP' not in df.columns:
             df['PP'] = 0.0 # doesn't exist
        df['PP'] = pd.to_numeric(df['PP'], errors='coerce').fillna(0)

        return df
    return pd.DataFrame() 


def parse_top_ranks_section(html_source, utc_offset):
    
    soup = BeautifulSoup(html_source, 'html.parser')

    pinned_data = []
    top_data = []
    first_data = []

    SECTION_LIMIT = 100
    main_container = soup.find('div', {'data-page-id': 'top_ranks'})

    if not main_container:
        print("Error: Could not find the main 'top_ranks' container (data-page-id='top_ranks').")
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    play_item_selector = ('div', {'class': 'play-detail--highlightable'})
    time_selector = ('time', {'class': 'js-timeago'})
    
    pp_span_selector = ('span', {'class': 'play-detail__pp'}) 
    pp_div_selector = ('div', {'class': 'play-detail__pp'})   

    headers = main_container.find_all('h3', class_='title--page-extra-small')
    print(f"Found {len(headers)} potential section headers in 'top_ranks'. Parsing items...")

    all_play_items = main_container.find_all(*play_item_selector)
    print(f"Found {len(all_play_items)} total highlightable play items using selector: {play_item_selector}.")

    pinned_count = 0
    top_count = 0
    first_count = 0

    print("\n--- Starting Item Processing ---")
    for item_index, item in enumerate(all_play_items):
        current_section_for_item = "Unknown"
        header = item.find_previous('h3', class_='title--page-extra-small')
        if header:
             header_text_content = header.get_text(strip=True)
             if "Pinned" in header_text_content: current_section_for_item="Pinned"
             elif "Best Performance" in header_text_content: current_section_for_item="Top Performance"
             elif "First Place" in header_text_content: current_section_for_item="First Place"
             else: current_section_for_item="Unknown Section"

        
        if current_section_for_item == "Pinned" and pinned_count >= SECTION_LIMIT: continue
        if current_section_for_item == "Top Performance" and top_count >= SECTION_LIMIT: continue
        if current_section_for_item == "First Place" and first_count >= SECTION_LIMIT: continue
        if current_section_for_item == "Unknown Section": continue

        timestamp = None
        pp_value = 0.0 

        
        time_tag = item.find(*time_selector)
        if time_tag and time_tag.has_attr('datetime'):
            utc_time_str = time_tag['datetime']
            try:
                utc_dt = datetime.fromisoformat(utc_time_str.replace('Z', '+00:00'))
                timestamp = utc_dt + timedelta(hours=utc_offset)
            except ValueError:
                print(f"Warning (Item {item_index}): Could not parse datetime '{utc_time_str}' in section {current_section_for_item}")
                continue
        else:
            print(f"Warning (Item {item_index}): Could not find timestamp in section {current_section_for_item}")
            continue

        
        found_pp = False
        
        pp_element_span = item.find(*pp_span_selector)
        if pp_element_span and pp_element_span.has_attr('data-orig-title'):
            raw_attribute_value = pp_element_span['data-orig-title']
            try:
                pp_value = float(raw_attribute_value)
                found_pp = True
                # print(f"Debug Item {item_index} ({current_section_for_item}): Found PP via span data-orig-title='{raw_attribute_value}', Final PP Value={pp_value}")
            except (ValueError, TypeError):
                print(f"Debug Item {item_index} ({current_section_for_item}): Found span with data-orig-title but couldn't convert '{raw_attribute_value}' to float.")
                pp_value = 0.0 

        
        if not found_pp:
            pp_element_div = item.find(*pp_div_selector)
            if pp_element_div:
                
                inner_span = pp_element_div.select_one('span[title]')
                if inner_span and inner_span.has_attr('title'):
                    raw_attribute_value = inner_span['title']
                    
                    pp_cleaned = raw_attribute_value.replace(',', '')
                    
                    if not any(char.isdigit() for char in pp_cleaned):
                        print(f"Debug Item {item_index} ({current_section_for_item}): Found div > span title but value is not numeric: '{raw_attribute_value}'. Setting PP to 0.0.")
                        pp_value = 0.0
                    else:
                        try:
                            pp_value = float(pp_cleaned)
                            found_pp = True
                            # print(f"Debug Item {item_index} ({current_section_for_item}): Found PP via div > span title='{raw_attribute_value}', Final PP Value={pp_value}")
                        except (ValueError, TypeError):
                            print(f"Debug Item {item_index} ({current_section_for_item}): Found div > span title but couldn't convert '{raw_attribute_value}' (cleaned: '{pp_cleaned}') to float.")
                            pp_value = 0.0 # Fallback
                # else: 
                   # print(f"Debug Item {item_index} ({current_section_for_item}): Found div.play-detail__pp but no inner span[title].")
                   # pp_value remains 0.0
            # else: 
                # pp_value remains 0.0

        
        if not found_pp:
            
            print(f"Debug Item {item_index} ({current_section_for_item}): Could not find PP value using known structures. Setting PP to 0.0.")
            pp_value = 0.0 
       

        
        if timestamp: # Ensure we have a timestamp
            data_point = {'Timestamp': timestamp, 'PP': pp_value} 
            if current_section_for_item == "Pinned" and pinned_count < SECTION_LIMIT:
                pinned_data.append(data_point)
                pinned_count += 1
            elif current_section_for_item == "Top Performance" and top_count < SECTION_LIMIT:
                top_data.append(data_point)
                top_count += 1
            elif current_section_for_item == "First Place" and first_count < SECTION_LIMIT:
                
                first_data.append(data_point)
                first_count += 1

    
    df_pinned = pd.DataFrame(pinned_data)
    df_top = pd.DataFrame(top_data)
    df_first = pd.DataFrame(first_data)

    print(f"Parsed and limited to: {len(df_pinned)} pinned, {len(df_top)} top performance, {len(df_first)} first place plays.")
    
    return df_pinned, df_top, df_first



def plot_section_data(df, section_name, osu_id):
    """Generates a scatter plot of Individual PP vs. Hour with dynamic Y-axis."""
    if df.empty:
        print(f"No data found for '{section_name}'. Skipping plot.")
        return
    
    if 'PP' not in df.columns or 'Hour' not in df.columns:
        print(f"Required columns ('PP', 'Hour') not found for '{section_name}' after enhancement. Skipping plot.")
        return

    
    hours_jittered = df['Hour'] + np.random.rand(len(df)) * 0.6 - 0.3
    pp_values = df['PP']
    hours_ticks = list(range(24))

    plt.figure(figsize=(14, 7))
    sns.set_theme(style="whitegrid")
    plt.scatter(hours_jittered, pp_values, alpha=0.6, s=50, label=f'Plays (n={len(df)})')

    plt.xlabel("Hour of Day (Local Time)")
    plt.ylabel("PP Value of Play")
    plt.title(f"Individual Play PP vs. Hour ({section_name} - First {len(df)} Plays) for {osu_id}")
    plt.xticks(hours_ticks, [str(h) for h in hours_ticks])

    
    min_y = 0
    actual_max_pp = df['PP'].max() 
    if pd.isna(actual_max_pp) or actual_max_pp <= 0: 
        actual_max_pp = 0
        final_max_y = 100 
    else:
        target_max_y = actual_max_pp + 100
        
        rounded_max_y = math.ceil(target_max_y / 100.0) * 100
        final_max_y = rounded_max_y

    plt.ylim(bottom=min_y, top=final_max_y)
    

    plt.grid(axis='both', linestyle='--')
    plt.legend()
    plt.tight_layout()

    safe_section_name = re.sub(r'\W+', '_', section_name).lower()
    filename = f"{osu_id}_{safe_section_name}_scatter_pp_hourly.png"
    try:
        plt.savefig(filename)
        print(f"Saved plot to {filename}")
    except Exception as e:
        print(f"Error saving plot {filename}: {e}")

    plt.show() # This line blocks until the plot window is closed

def plot_hourly_counts(df, section_name, user_id):
    """Generates a bar graph of Score Count vs. Hour for a given section DataFrame."""
    if df.empty:
        print(f"No data found for '{section_name}'. Skipping hourly count plot.")
        return
    
    if 'Hour' not in df.columns:
        print(f"Required column 'Hour' not found for '{section_name}' after enhancement. Skipping hourly count plot.")
        return

    
    hourly_counts = df['Hour'].value_counts()
    
    hourly_counts = hourly_counts.reindex(range(24), fill_value=0).sort_index() 

    hours_ticks = list(range(24))

    plt.figure(figsize=(14, 7)) 
    sns.set_theme(style="whitegrid")

    plt.bar(hours_ticks, hourly_counts.values, color='lightblue', label=f'Score Count (n={len(df)})')

    plt.xlabel("Hour of Day (Local Time)")
    plt.ylabel("Number of Scores Set")
    plt.title(f"Hourly Score Count ({section_name} - First {len(df)} Plays) for {user_id}")
    plt.xticks(hours_ticks, [str(h) for h in hours_ticks]) 
    plt.ylim(bottom=0) 
    
    
    max_count = hourly_counts.max() if not hourly_counts.empty else 0
    plt.ylim(bottom=0, top=max(5, max_count + 1)) 

    plt.grid(axis='y', linestyle='--') 
    plt.legend()
    plt.tight_layout()

    
    safe_section_name = re.sub(r'\W+', '_', section_name).lower()
    
    filename = f"{user_id}_{safe_section_name}_hourly_counts.png"
    try:
        plt.savefig(filename)
        print(f"Saved plot to {filename}")
    except Exception as e:
        print(f"Error saving plot {filename}: {e}")

    plt.show() 

def perform_advanced_analysis(df_dict):
    """Performs advanced numerical analysis to suggest optimal playing times."""
    print("\n" + "="*20 + " Advanced Analysis " + "="*20)

    
    df_top = df_dict.get("Top Performance")
    if df_top is None or df_top.empty or 'PP' not in df_top.columns or df_top['PP'].sum() <= 0:
        print("Insufficient 'Top Performance' data with PP > 0 for advanced analysis.")
        
        print("="*58)
        return

    
    all_top_pp = df_top['PP'].dropna()
    if all_top_pp.empty:
        print("No valid PP values found in Top Performance data.")
        print("="*58)
        return
        
    try:
        pp_median = all_top_pp.median()
        pp_75th = all_top_pp.quantile(0.75)
        pp_90th = all_top_pp.quantile(0.90)
        print(f"Overall Top Performance PP Stats:")
        print(f"  Median: {pp_median:.2f}, 75th Percentile: {pp_75th:.2f}, 90th Percentile: {pp_90th:.2f}")
        
        good_score_threshold = pp_75th
        print(f"Using PP > {good_score_threshold:.2f} as threshold for 'Good Scores'")
    except Exception as e:
        print(f"Could not calculate PP percentiles: {e}. Using default threshold.")
        good_score_threshold = all_top_pp.mean() 

    
    hourly_stats = df_top.groupby('Hour')['PP'].agg(['mean', 'median', 'std', 'count', 'max'])
    # Count scores above the threshold per hour
    hourly_stats['good_count'] = df_top[df_top['PP'] > good_score_threshold].groupby('Hour')['PP'].count()
    
    hourly_stats = hourly_stats.reindex(range(24), fill_value=0).fillna(0) 

    print("\n--- Hourly Performance Summary (Top Performance) ---")
    print(hourly_stats)

    
    peak_avg_pp_hour = hourly_stats['mean'].idxmax()
    peak_median_pp_hour = hourly_stats['median'].idxmax()
    peak_good_count_hour = hourly_stats['good_count'].idxmax()
    
    print("\n--- Peak Hour Analysis ---")
    print(f"Hour with Highest Average PP:   {peak_avg_pp_hour} ({hourly_stats.loc[peak_avg_pp_hour, 'mean']:.2f} PP)")
    print(f"Hour with Highest Median PP:    {peak_median_pp_hour} ({hourly_stats.loc[peak_median_pp_hour, 'median']:.2f} PP)")
    print(f"Hour with Most 'Good' Scores (> {good_score_threshold:.2f} PP): {peak_good_count_hour} ({int(hourly_stats.loc[peak_good_count_hour, 'good_count'])} scores)")

    
    avg_median_pp = hourly_stats['median'].mean()
    avg_std_pp = hourly_stats['std'].mean()
    consistent_high_hours = hourly_stats[(hourly_stats['median'] > avg_median_pp) & (hourly_stats['std'] < avg_std_pp)].index.tolist()
    if consistent_high_hours:
         print(f"Hours with Above Average Median PP and Below Average STD (Consistent): {consistent_high_hours}")


    
    window_size = 3
    
    pad_width = window_size // 2
    
    # Moving Average on Average PP
    avg_pp_padded = np.pad(hourly_stats['mean'].values, (pad_width, pad_width), mode='wrap')
    avg_pp_ma = np.convolve(avg_pp_padded, np.ones(window_size)/window_size, mode='valid')
    
    # Moving Average on Count of Good Scores
    good_count_padded = np.pad(hourly_stats['good_count'].values, (pad_width, pad_width), mode='wrap')
    good_count_ma = np.convolve(good_count_padded, np.ones(window_size)/window_size, mode='valid')

    print(f"\n--- Sustained Performance ({window_size}-Hour Moving Average) ---")
    best_avg_pp_period_start = np.argmax(avg_pp_ma)
    print(f"Best Period (Avg PP): Hour {best_avg_pp_period_start} (+ {window_size-1} hours), Avg PP: {avg_pp_ma.max():.2f}")
    
    best_good_count_period_start = np.argmax(good_count_ma)
    print(f"Best Period (Good Score Count): Hour {best_good_count_period_start} (+ {window_size-1} hours), Avg Good Scores/hr: {good_count_ma.max():.2f}")

    
    print("\n--- Recommendations ---")
    
    recommended_hours = set([peak_avg_pp_hour, peak_median_pp_hour, peak_good_count_hour, 
                             best_avg_pp_period_start, best_good_count_period_start])
    
    for i in range(window_size):
        recommended_hours.add((best_avg_pp_period_start + i) % 24)
        recommended_hours.add((best_good_count_period_start + i) % 24)
        
    if consistent_high_hours:
         recommended_hours.update(consistent_high_hours)

    print(f"Based on various metrics (peak hours, sustained periods, consistency), potentially optimal hours to play appear to be around:")
    print(f"-> {sorted(list(recommended_hours))}")
    print("Consider focusing on hours with high average/median PP and high counts of scores above your 75th percentile.")
    print("Also look at periods identified by the moving average for sustained performance.")

    print("\n" + "="*58)


if __name__ == "__main__":
    if not USER_ID_INPUT:
        osu_id = input("Enter the osu! username or ID: ") 
    else:
        osu_id = USER_ID_INPUT 

    driver = setup_driver(CHROMEDRIVER_PATH)

    if driver:
        df_results = {} 
        html_source = None
        try:
            profile_url = f"https://osu.ppy.sh/users/{osu_id}"
            print(f"Navigating to {profile_url}...")
            driver.get(profile_url)

            target_container_selector = (By.CSS_SELECTOR, 'div[data-page-id="top_ranks"]')
            try:
                 WebDriverWait(driver, 15).until(
                     EC.presence_of_element_located(target_container_selector)
                 )
                 print("Profile page and 'top_ranks' container loaded.")
            except TimeoutException:
                 print(f"Error: Could not load profile page or find 'top_ranks' container for {osu_id}.")
                 driver.quit()
                 exit()

            click_all_show_more(driver, target_container_selector)

            print("Getting final page source...")
            time.sleep(1)
            html_source = driver.page_source
            print("Page source retrieved.")

        except Exception as e:
            print(f"An error occurred during Selenium interaction: {e}")
            html_source = None
        finally:
            print("Closing browser...")
            driver.quit()

        if html_source:
            print("Parsing 'top_ranks' section...")
            
            df_pinned_raw, df_top_raw, df_first_raw = parse_top_ranks_section(html_source, utc_offset_hours)

            
            print("Enhancing DataFrames...")
            df_results["Pinned Scores"] = enhance_df(df_pinned_raw)
            df_results["Top Performance"] = enhance_df(df_top_raw)
            df_results["First Place Ranks"] = enhance_df(df_first_raw)

            
            perform_advanced_analysis(df_results) 

            
            print("\n--- Generating Plots ---")
            for section_name, df in df_results.items():
                 
                 print(f"\nGenerating Scatter Plot for: {section_name}")
                 plot_section_data(df, section_name, osu_id) 

                 
                 print(f"\nGenerating Hourly Count Plot for: {section_name}")
                 plot_hourly_counts(df, section_name, osu_id) 

        else:
            print("Failed to retrieve page source. Cannot analyze data.")

    print("\nAnalysis complete.")