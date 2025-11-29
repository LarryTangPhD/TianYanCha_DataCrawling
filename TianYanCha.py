"""
天眼查企业信息爬虫脚本
根据CSV文件中的企业名称列表，逐个从天眼查搜索并提取企业基本信息
"""

import csv
import time
import sys
import io
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, List
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

# 尝试导入webdriver-manager（可选，如果安装了会自动管理驱动）
try:
    from webdriver_manager.chrome import ChromeDriverManager
    WEBDRIVER_MANAGER_AVAILABLE = True
except ImportError:
    WEBDRIVER_MANAGER_AVAILABLE = False

# 设置标准输出编码，避免Windows控制台编码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')


class TianYanChaCrawler:
    """天眼查爬虫类"""
    
    BASE_URL = "https://www.tianyancha.com/nsearch"
    
    def __init__(self, headless=False, wait_time=10):
        """
        初始化爬虫
        
        Args:
            headless: 是否使用无头模式（不显示浏览器窗口）
            wait_time: 页面加载等待时间（秒）
        """
        self.wait_time = wait_time
        self.driver = None
        self.headless = headless
        self._init_driver()
        # 初始化时打开搜索页面
        self._init_search_page()
    
    def _init_driver(self):
        """初始化浏览器驱动"""
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # 设置User-Agent
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        try:
            # 如果安装了webdriver-manager，使用它自动管理驱动
            if WEBDRIVER_MANAGER_AVAILABLE:
                service = Service(ChromeDriverManager().install())
                self.driver = webdriver.Chrome(service=service, options=chrome_options)
            else:
                # 否则使用系统PATH中的ChromeDriver
                self.driver = webdriver.Chrome(options=chrome_options)
            
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            print("✓ 浏览器驱动初始化成功")
        except Exception as e:
            print(f"✗ 浏览器驱动初始化失败: {e}")
            print("请确保已安装Chrome浏览器")
            if not WEBDRIVER_MANAGER_AVAILABLE:
                print("提示：安装 webdriver-manager 可以自动管理ChromeDriver：")
                print("  pip install webdriver-manager")
            raise
    
    def _init_search_page(self):
        """初始化搜索页面（只打开一次）"""
        try:
            print("正在打开天眼查搜索页面...")
            self.driver.get(self.BASE_URL)
            time.sleep(3)  # 等待页面加载
            print("✓ 搜索页面已打开，请手动登录会员账号后按回车继续...")
            input("（按回车键继续）")
        except Exception as e:
            print(f"⚠ 打开搜索页面时出错: {e}")
    
    def _ensure_search_page(self):
        """确保当前在搜索页面，如果不在则返回搜索页面"""
        try:
            current_url = self.driver.current_url
            # 检查是否在搜索页面
            if '/nsearch' in current_url or '/search' in current_url or 'tianyancha.com' in current_url and '/company/' not in current_url and '/firm/' not in current_url:
                return True
            
            # 如果不在搜索页面，返回搜索页面
            print("  → 返回搜索页面...")
            self.driver.get(self.BASE_URL)
            time.sleep(2)
            return True
        except Exception as e:
            print(f"  ⚠ 确保搜索页面时出错: {e}")
            try:
                self.driver.get(self.BASE_URL)
                time.sleep(2)
                return True
            except:
                return False
    
    def _perform_search(self, company_name: str) -> bool:
        """
        在当前页面上执行搜索操作
        
        Args:
            company_name: 企业名称
            
        Returns:
            是否成功执行搜索
        """
        try:
            # 确保在搜索页面
            if not self._ensure_search_page():
                return False
            
            # 尝试多种搜索框选择器
            search_input_selectors = [
                "input[type='text'][placeholder*='搜索']",
                "input[type='text'][placeholder*='企业']",
                "input[type='text'][name*='key']",
                "input[type='text'][id*='search']",
                "input[type='text'][class*='search']",
                "input[type='text']",
                "#home-main-search",
                ".search-input",
                "[class*='search-input']",
                "[class*='search-box'] input",
            ]
            
            search_input = None
            for selector in search_input_selectors:
                try:
                    elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for elem in elements:
                        # 检查元素是否可见且可编辑
                        if elem.is_displayed() and elem.is_enabled():
                            search_input = elem
                            break
                    if search_input:
                        break
                except:
                    continue
            
            if not search_input:
                print(f"  ⚠ 未找到搜索框，尝试使用URL方式搜索")
                # 如果找不到搜索框，使用URL方式（但保持在同一浏览器会话中）
                encoded_name = urllib.parse.quote(company_name)
                search_url = f"{self.BASE_URL}?key={encoded_name}"
                self.driver.get(search_url)
                time.sleep(3)
                return True
            
            # 清空搜索框并输入新内容
            # 使用多种方法确保输入框被完全清空
            try:
                # 方法1: 使用clear()方法
                search_input.clear()
                time.sleep(0.5)

                # 方法2: 如果clear()不工作，使用Ctrl+A + Delete
                from selenium.webdriver.common.keys import Keys
                search_input.send_keys(Keys.CONTROL, 'a')  # 全选
                time.sleep(0.1)
                search_input.send_keys(Keys.DELETE)  # 删除
                time.sleep(0.5)

                # 方法3: 再次确认清空
                current_value = search_input.get_attribute('value')
                if current_value:
                    # 如果还有内容，强制设置为空
                    self.driver.execute_script("arguments[0].value = '';", search_input)
                    time.sleep(0.5)

            except Exception as e:
                print(f"  ⚠ 清空搜索框时出错: {e}")
                # 最后尝试使用JavaScript清空
                try:
                    self.driver.execute_script("arguments[0].value = '';", search_input)
                    time.sleep(0.5)
                except:
                    pass

            # 输入新内容
            search_input.send_keys(company_name)
            time.sleep(0.5)
            
            # 尝试点击搜索按钮
            search_button_selectors = [
                "button[type='submit']",
                "button[class*='search']",
                "[class*='search-btn']",
                ".search-button",
                "input[type='submit']",
                "[class*='btn-search']",
            ]
            
            search_clicked = False
            for selector in search_button_selectors:
                try:
                    buttons = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for button in buttons:
                        if button.is_displayed() and button.is_enabled():
                            button.click()
                            search_clicked = True
                            break
                    if search_clicked:
                        break
                except:
                    continue
            
            # 如果没找到按钮，尝试按回车键
            if not search_clicked:
                from selenium.webdriver.common.keys import Keys
                search_input.send_keys(Keys.RETURN)
            
            # 等待搜索结果加载
            time.sleep(3)
            
            # 等待搜索结果出现
            try:
                WebDriverWait(self.driver, self.wait_time).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
                time.sleep(2)  # 额外等待动态内容加载
            except TimeoutException:
                print(f"  ⚠ 页面加载超时，尝试继续...")
            
            return True
            
        except Exception as e:
            print(f"  ⚠ 执行搜索操作时出错: {e}")
            # 如果搜索框操作失败，回退到URL方式
            try:
                encoded_name = urllib.parse.quote(company_name)
                search_url = f"{self.BASE_URL}?key={encoded_name}"
                self.driver.get(search_url)
                time.sleep(3)
                return True
            except:
                return False
    
    def search_company(self, company_name: str) -> Optional[Dict]:
        """
        搜索企业并提取基本信息（在同一页面上操作）
        
        Args:
            company_name: 企业名称
            
        Returns:
            包含企业信息的字典，如果失败返回None
        """
        try:
            print(f"正在搜索: {company_name}")
            
            # 在当前页面上执行搜索
            if not self._perform_search(company_name):
                print(f"  ✗ 搜索操作失败")
                return None
            
            # 提取企业信息
            company_info = self._extract_company_info(company_name)
            
            if company_info:
                print(f"  ✓ 成功提取信息")
                # 提取完成后，确保返回搜索页面以便下次搜索
                self._ensure_search_page()
                return company_info
            else:
                print(f"  ✗ 未能提取到信息")
                # 即使提取失败，也返回搜索页面
                self._ensure_search_page()
                return None
                
        except Exception as e:
            print(f"  ✗ 搜索失败: {e}")
            # 出错时也尝试返回搜索页面
            try:
                self._ensure_search_page()
            except:
                pass
            return None
    
    def _extract_company_info(self, company_name: str) -> Optional[Dict]:
        """
        从搜索结果页面提取企业信息（使用结构化CSS选择器）

        Args:
            company_name: 企业名称

        Returns:
            包含企业信息的字典
        """
        try:
            # 初始化信息字典
            info = {
                '搜索名称': company_name,
                '公司名称': '',
                '状态': '',
                '法定代表人': '',
                '注册资本': '',
                '成立日期': '',
                '统一社会信用代码': '',
                '电话': '',
                '邮箱': '',
                '地址': '',
                '风险信息': '',
                '提取时间': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }

            # 查找搜索结果项（使用结构化的CSS选择器）
            # 主要容器：搜索结果卡片
            result_selectors = [
                ".index_search-item-center__Q2ai5",
                "[class*='search-item-center']",
                "[class*='result-item']",
                ".search-result-item",
            ]

            result_container = None
            for selector in result_selectors:
                try:
                    containers = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if containers:
                        # 找到第一个包含公司名称的容器
                        for container in containers:
                            try:
                                name_elem = container.find_element(By.CSS_SELECTOR, ".index_name__qEdWi a span, .index_name__qEdWi a em, [class*='name'] a")
                                if name_elem and company_name in name_elem.text:
                                    result_container = container
                                    break
                            except:
                                continue
                        if result_container:
                            break
                except:
                    continue

            if not result_container:
                print(f"  ⚠ 未找到匹配的搜索结果容器")
                return None

            # 1. 提取公司名称
            try:
                name_selectors = [
                    ".index_name__qEdWi a span em",
                    ".index_name__qEdWi a span",
                    ".index_name__qEdWi a em",
                    ".index_name__qEdWi a",
                    "[class*='name'] a span",
                    "[class*='name'] a",
                ]
                for selector in name_selectors:
                    try:
                        name_elem = result_container.find_element(By.CSS_SELECTOR, selector)
                        if name_elem:
                            info['公司名称'] = name_elem.text.strip()
                            break
                    except:
                        continue
            except:
                pass

            # 2. 提取状态
            try:
                status_selectors = [
                    ".index_tag-status__sae3i .index_tag-btn__hb6Lc",
                    "[class*='tag-status'] [class*='tag-btn']",
                    "[class*='status']",
                ]
                for selector in status_selectors:
                    try:
                        status_elem = result_container.find_element(By.CSS_SELECTOR, selector)
                        if status_elem:
                            info['状态'] = status_elem.text.strip()
                            break
                    except:
                        continue
            except:
                pass

            # 3. 提取法定代表人
            try:
                legal_selectors = [
                    ".index_info-col__UVcZb",
                    "[class*='info-col']",
                ]
                for selector in legal_selectors:
                    try:
                        cols = result_container.find_elements(By.CSS_SELECTOR, selector)
                        for col in cols:
                            col_text = col.text.strip()
                            if '法定代表人' in col_text or '法人' in col_text:
                                # 提取冒号后的内容
                                if '：' in col_text:
                                    info['法定代表人'] = col_text.split('：', 1)[1].strip()
                                elif ':' in col_text:
                                    info['法定代表人'] = col_text.split(':', 1)[1].strip()
                                break
                        if info['法定代表人']:
                            break
                    except:
                        continue
            except:
                pass

            # 4. 提取注册资本
            try:
                for selector in [".index_info-col__UVcZb", "[class*='info-col']"]:
                    try:
                        cols = result_container.find_elements(By.CSS_SELECTOR, selector)
                        for col in cols:
                            col_text = col.text.strip()
                            if '注册资本' in col_text:
                                if '：' in col_text:
                                    info['注册资本'] = col_text.split('：', 1)[1].strip()
                                elif ':' in col_text:
                                    info['注册资本'] = col_text.split(':', 1)[1].strip()
                                break
                        if info['注册资本']:
                            break
                    except:
                        continue
            except:
                pass

            # 5. 提取成立日期
            try:
                for selector in [".index_info-col__UVcZb", "[class*='info-col']"]:
                    try:
                        cols = result_container.find_elements(By.CSS_SELECTOR, selector)
                        for col in cols:
                            col_text = col.text.strip()
                            if '成立日期' in col_text or '成立时间' in col_text or '注册日期' in col_text:
                                if '：' in col_text:
                                    info['成立日期'] = col_text.split('：', 1)[1].strip()
                                elif ':' in col_text:
                                    info['成立日期'] = col_text.split(':', 1)[1].strip()
                                break
                        if info['成立日期']:
                            break
                    except:
                        continue
            except:
                pass

            # 6. 提取统一社会信用代码
            try:
                code_selectors = [
                    ".index_credit-code__kWuDZ .index_value__Pl0Nh",
                    "[class*='credit-code'] [class*='value']",
                    "[class*='credit-code']",
                ]
                for selector in code_selectors:
                    try:
                        code_elem = result_container.find_element(By.CSS_SELECTOR, selector)
                        if code_elem:
                            info['统一社会信用代码'] = code_elem.text.strip()
                            break
                    except:
                        continue
            except:
                pass

            # 7. 提取电话
            try:
                contact_selectors = [
                    ".index_contact-col__7AboU",
                    "[class*='contact-col']",
                ]
                for selector in contact_selectors:
                    try:
                        cols = result_container.find_elements(By.CSS_SELECTOR, selector)
                        for col in cols:
                            col_text = col.text.strip()
                            if '电话' in col_text and '：' in col_text:
                                # 提取电话号码（去掉"更多X"等额外信息）
                                phone_part = col_text.split('：', 1)[1].strip()
                                # 移除"更多"相关文本
                                phone_part = phone_part.split('更多')[0].strip()
                                # 提取电话号码
                                import re
                                phone_match = re.search(r'([0-9\-+\s]{7,})', phone_part)
                                if phone_match:
                                    info['电话'] = phone_match.group(1).strip()
                                    break
                        if info['电话']:
                            break
                    except:
                        continue
            except:
                pass

            # 8. 提取邮箱
            try:
                email_selectors = [
                    ".index_contact-col__7AboU a[href*='mailto']",
                    "[class*='contact-col'] a[href*='mailto']",
                    "a[href*='mailto']",
                ]
                for selector in email_selectors:
                    try:
                        email_elem = result_container.find_element(By.CSS_SELECTOR, selector)
                        if email_elem:
                            href = email_elem.get_attribute('href')
                            if href and 'mailto:' in href:
                                info['邮箱'] = href.replace('mailto:', '').strip()
                                break
                    except:
                        continue
            except:
                pass

            # 9. 提取地址
            try:
                address_selectors = [
                    ".index_address__mHjQD .index_value__Pl0Nh",
                    "[class*='address'] [class*='value']",
                    "[class*='address']",
                ]
                for selector in address_selectors:
                    try:
                        address_elem = result_container.find_element(By.CSS_SELECTOR, selector)
                        if address_elem:
                            info['地址'] = address_elem.text.strip()
                            break
                    except:
                        continue
            except:
                pass

            # 10. 提取风险信息
            try:
                risk_selectors = [
                    ".index_risk-count__zyBjB em",
                    "[class*='risk-count'] em",
                    ".index_risk-count__zyBjB",
                ]
                for selector in risk_selectors:
                    try:
                        risk_elem = result_container.find_element(By.CSS_SELECTOR, selector)
                        if risk_elem:
                            risk_count = risk_elem.text.strip()
                            info['风险信息'] = f"{risk_count}条周边风险"
                            break
                    except:
                        continue
            except:
                pass

            # 如果至少提取到了公司名称，返回结果
            if info['公司名称']:
                print(f"  ✓ 成功提取结构化信息")
                return info
            else:
                print(f"  ⚠ 未提取到公司名称")
                return None

        except Exception as e:
            print(f"  ⚠ 提取结构化信息时出错: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _try_extract_from_detail_page(self, company_name: str) -> Optional[Dict]:
        """
        尝试点击第一个搜索结果进入详情页并提取信息
        
        注意：此方法已不再使用，当前版本仅在一级页面（搜索结果页）提取信息，不进入详情页。
        保留此方法以备将来需要时使用。
        
        Args:
            company_name: 企业名称
            
        Returns:
            包含企业信息的字典，如果失败返回None
        """
        import re
        
        try:
            # 查找指向公司详情页的链接
            detail_link_selectors = [
                "a[href*='/company/']",
                "a[href*='/firm/']",
                "[class*='result'] a[href*='company']",
                "[class*='item'] a[href*='company']",
            ]
            
            detail_link = None
            for selector in detail_link_selectors:
                try:
                    links = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for link in links:
                        href = link.get_attribute('href') or ''
                        text = link.text.strip()
                        # 检查链接是否包含公司名称或指向详情页
                        if (company_name in text or 
                            ('/company/' in href or '/firm/' in href) and 
                            href.startswith('http')):
                            detail_link = link
                            break
                    if detail_link:
                        break
                except:
                    continue
            
            # 如果找到详情页链接，尝试点击进入
            if detail_link:
                try:
                    detail_url = detail_link.get_attribute('href')
                    if detail_url and detail_url.startswith('http'):
                        print(f"  → 尝试进入详情页...")
                        # 使用get方法打开详情页（在同一浏览器会话中，保持登录状态）
                        self.driver.get(detail_url)
                        time.sleep(3)  # 等待详情页加载
                        
                        # 从详情页提取信息
                        page_source = self.driver.page_source
                        page_text = self.driver.find_element(By.TAG_NAME, "body").text if self.driver.find_elements(By.TAG_NAME, "body") else ""
                        
                        info = {
                            '搜索名称': company_name,
                            '公司名称': company_name,
                            '状态': '',
                            '法定代表人': '',
                            '注册资本': '',
                            '成立日期': '',
                            '统一社会信用代码': '',
                            '电话': '',
                            '邮箱': '',
                            '地址': '',
                            '风险信息': '',
                            '提取时间': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        }
                        
                        # 从详情页提取公司名称
                        name_selectors = [
                            "h1",
                            ".company-name",
                            "[class*='company-name']",
                            "[class*='name'] h1",
                            "[class*='name'] h2",
                        ]
                        for selector in name_selectors:
                            try:
                                name_elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                                name_text = name_elem.text.strip()
                                if name_text:
                                    info['公司名称'] = name_text
                                    break
                            except:
                                continue
                        
                        # 从详情页提取详细信息（使用更精确的选择器）
                        # 这里可以添加更多针对详情页的选择器
                        # 暂时使用文本提取方法
                        detail_text = page_text
                        
                        # 提取各种信息
                        patterns = {
                            '法定代表人': [r'法定代表人[：:\s]*([^\n<：:]+)', r'法人[：:\s]*([^\n<：:]+)'],
                            '注册资本': [r'注册资本[：:\s]*([^\n<：:]+)'],
                            '成立日期': [r'成立日期[：:\s]*([^\n<：:]+)', r'成立时间[：:\s]*([^\n<：:]+)'],
                            '统一社会信用代码': [r'统一社会信用代码[：:\s]*([A-Z0-9]{18})', r'信用代码[：:\s]*([A-Z0-9]{18})'],
                            '电话': [r'电话[：:\s]*([0-9\-+\s]{7,})'],
                            '邮箱': [r'邮箱[：:\s]*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})'],
                            '地址': [r'地址[：:\s]*([^\n<：:]{10,})'],
                            '状态': [r'(存续|注销|吊销|迁出|迁入|撤销|清算|停业|已歇业|责令关闭|解散|在营|开业)'],
                        }
                        
                        for field, field_patterns in patterns.items():
                            for pattern in field_patterns:
                                match = re.search(pattern, page_source)
                                if not match:
                                    match = re.search(pattern, detail_text)
                                if match:
                                    value = re.sub(r'<[^>]+>', '', match.group(1)).strip()
                                    if value and (field != '地址' or len(value) >= 10):
                                        info[field] = value[:200] if field == '地址' else value
                                        break
                        
                        # 如果提取到了信息，返回（注意：不在这里返回搜索页面，由调用者处理）
                        if info['公司名称'] or info['状态'] or info['法定代表人']:
                            return info
                except Exception as e:
                    print(f"  ⚠ 进入详情页失败: {e}")
                    # 不需要手动返回，由调用者统一处理
            
            return None
        except Exception as e:
            print(f"  ⚠ 尝试进入详情页时出错: {e}")
            return None
    
    def _extract_from_page_text(self, company_name: str, page_text: str) -> Optional[Dict]:
        """
        从页面文本中提取企业信息（备用方法）
        
        Args:
            company_name: 企业名称
            page_text: 页面文本内容（HTML源码或纯文本）
            
        Returns:
            包含企业信息的字典
        """
        import re
        
        info = {
            '搜索名称': company_name,
            '公司名称': company_name,  # 至少使用搜索名称
            '状态': '',
            '法定代表人': '',
            '注册资本': '',
            '成立日期': '',
            '统一社会信用代码': '',
            '电话': '',
            '邮箱': '',
            '地址': '',
            '风险信息': '',
            '提取时间': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        # 清理HTML标签
        clean_text = re.sub(r'<[^>]+>', ' ', page_text)
        clean_text = re.sub(r'\s+', ' ', clean_text)
        
        # 从页面文本中提取信息（使用多种模式）
        # 法定代表人
        legal_patterns = [
            r'法定代表人[：:\s]*([^\n<：:]+)',
            r'法人[：:\s]*([^\n<：:]+)',
        ]
        for pattern in legal_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['法定代表人'] = match.group(1).strip()
                break
        
        # 注册资本
        capital_patterns = [
            r'注册资本[：:\s]*([^\n<：:]+)',
        ]
        for pattern in capital_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['注册资本'] = match.group(1).strip()
                break
        
        # 成立日期
        date_patterns = [
            r'成立日期[：:\s]*([^\n<：:]+)',
            r'成立时间[：:\s]*([^\n<：:]+)',
            r'注册日期[：:\s]*([^\n<：:]+)',
        ]
        for pattern in date_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['成立日期'] = match.group(1).strip()
                break
        
        # 统一社会信用代码
        code_patterns = [
            r'统一社会信用代码[：:\s]*([A-Z0-9]{18})',
            r'信用代码[：:\s]*([A-Z0-9]{18})',
            r'统一社会信用代码[：:\s]*([^\n<：:]+)',
        ]
        for pattern in code_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['统一社会信用代码'] = match.group(1).strip()
                break
        
        # 电话
        phone_patterns = [
            r'电话[：:\s]*([0-9\-+\s]{7,})',
            r'联系电话[：:\s]*([0-9\-+\s]{7,})',
        ]
        for pattern in phone_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                phone = match.group(1).strip()
                if len(phone) >= 7:
                    info['电话'] = phone
                    break
        
        # 邮箱
        email_patterns = [
            r'邮箱[：:\s]*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
            r'联系邮箱[：:\s]*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
        ]
        for pattern in email_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['邮箱'] = match.group(1).strip()
                break
        
        # 地址
        address_patterns = [
            r'地址[：:\s]*([^\n<：:]{10,})',
            r'注册地址[：:\s]*([^\n<：:]{10,})',
        ]
        for pattern in address_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                address = match.group(1).strip()
                if len(address) >= 10:
                    info['地址'] = address[:200]
                    break
        
        # 风险信息
        risk_patterns = [
            r'(\d+)\s*条[^\n<]*风险',
            r'风险[^\n<]*(\d+)\s*条',
        ]
        for pattern in risk_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['风险信息'] = match.group(0).strip()
                break
        
        # 状态
        status_patterns = [
            r'(存续|注销|吊销|迁出|迁入|撤销|清算|停业|已歇业|责令关闭|解散|在营|开业)',
        ]
        for pattern in status_patterns:
            match = re.search(pattern, page_text)
            if not match:
                match = re.search(pattern, clean_text)
            if match:
                info['状态'] = match.group(1)
                break
        
        return info
    
    def close(self):
        """关闭浏览器"""
        if self.driver:
            self.driver.quit()
            print("✓ 浏览器已关闭")


def read_companies_from_csv(csv_file: str, company_column: str = None) -> List[str]:
    """
    从CSV文件中读取企业名称列表
    
    Args:
        csv_file: CSV文件路径
        company_column: 包含企业名称的列名，如果为None则自动检测
        
    Returns:
        企业名称列表
    """
    companies = []
    encodings = ['utf-8-sig', 'utf-8', 'gbk', 'gb2312']
    
    for encoding in encodings:
        try:
            with open(csv_file, 'r', encoding=encoding) as f:
                reader = csv.DictReader(f)
                
                # 清理列名中的空格（创建新的列表，因为fieldnames是只读的）
                cleaned_fieldnames = [name.strip() if name else name for name in reader.fieldnames]
                # 创建列名映射字典（原始列名 -> 清理后的列名）
                fieldname_mapping = {orig: cleaned for orig, cleaned in zip(reader.fieldnames, cleaned_fieldnames)}
                # 创建反向映射（清理后的列名 -> 原始列名）
                reverse_mapping = {cleaned: orig for orig, cleaned in zip(reader.fieldnames, cleaned_fieldnames)}
                
                # 如果没有指定列名，尝试自动检测
                if company_column is None:
                    # 查找可能包含公司名称的列
                    possible_columns = ['ContractorCompanyInfo', 'CompanyInfo', '公司名称', '企业名称', 'company', 'company_name']
                    for col in possible_columns:
                        # 尝试匹配（考虑空格）
                        for cleaned_field in cleaned_fieldnames:
                            if cleaned_field == col:
                                # 找到对应的原始列名
                                company_column = reverse_mapping[cleaned_field]
                                break
                        if company_column:
                            break
                    
                    # 如果还是没找到，使用第二列（通常第一列是索引）
                    if company_column is None and len(cleaned_fieldnames) > 1:
                        company_column = reverse_mapping[cleaned_fieldnames[1]]
                
                # 尝试匹配列名（考虑空格）
                matched_column = None
                if company_column:
                    # 清理输入的列名
                    cleaned_company_column = company_column.strip()
                    # 在清理后的列名中查找匹配
                    for cleaned_field in cleaned_fieldnames:
                        if cleaned_field == cleaned_company_column:
                            # 找到对应的原始列名
                            matched_column = reverse_mapping[cleaned_field]
                            break
                
                if matched_column:
                    for row in reader:
                        company = row.get(matched_column, '').strip()
                        # 去除可能的空格和特殊字符
                        company = company.strip()
                        if company and company not in companies:  # 去重
                            companies.append(company)
                else:
                    print(f"✗ 未找到列 '{company_column}' 在CSV文件中")
                    print(f"可用列: {', '.join(reader.fieldnames)}")
                    return []
            
            print(f"✓ 从 {csv_file} 读取了 {len(companies)} 个企业名称")
            break
            
        except UnicodeDecodeError:
            continue
        except Exception as e:
            print(f"✗ 读取CSV文件失败: {e}")
            return []
    
    return companies


def save_to_csv(rows: List[Dict], csv_file: str):
    """
    保存数据到CSV文件（批量保存）
    
    Args:
        rows: 数据行列表
        csv_file: 输出CSV文件路径
    """
    if not rows:
        print("✗ 没有数据需要保存")
        return False
    
    # 获取所有字段名
    fieldnames = list(rows[0].keys())
    
    try:
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        
        print(f"✓ 数据已保存到: {csv_file}")
        return True
    except Exception as e:
        print(f"✗ 保存CSV文件失败: {e}")
        return False


def append_to_csv(row: Dict, csv_file: str, fieldnames: Optional[List[str]] = None):
    """
    实时追加单条数据到CSV文件
    
    Args:
        row: 单条数据字典
        csv_file: 输出CSV文件路径
        fieldnames: 字段名列表，如果为None则从row中获取
    """
    if not row:
        return False
    
    # 获取字段名
    if fieldnames is None:
        fieldnames = list(row.keys())
    
    file_exists = Path(csv_file).exists()
    
    try:
        with open(csv_file, 'a', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            
            # 如果文件不存在，写入表头
            if not file_exists:
                writer.writeheader()
            
            # 写入数据行
            writer.writerow(row)
        
        return True
    except Exception as e:
        print(f"  ⚠ 实时保存失败: {e}")
        return False


def main():
    """主函数"""
    # 配置参数
    input_csv = 'movie_monthly_ProductionCompany.csv'  # 输入CSV文件路径（根目录）
    company_column = '出品公司'  # 包含企业名称的列名
    output_csv = f'tianyancha_movie_monthly_ProductionCompany_info_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'  # 输出文件（根目录）
    
    # 爬虫配置
    headless = False  # 是否使用无头模式（True=不显示浏览器，False=显示浏览器）
    delay_between_requests = 3  # 每次请求之间的延迟（秒），避免被封IP
    max_retries = 2  # 每个企业最多重试次数
    
    print("=" * 60)
    print("天眼查企业信息爬虫")
    print("=" * 60)
    print(f"输入文件: {input_csv}")
    print(f"输出文件: {output_csv}")
    print(f"无头模式: {headless}")
    print(f"请求延迟: {delay_between_requests}秒")
    print("=" * 60)
    print()
    
    # 检查输入文件是否存在
    if not Path(input_csv).exists():
        print(f"✗ 输入文件不存在: {input_csv}")
        print(f"请确保文件存在于当前目录")
        return
    
    # 读取企业列表
    companies = read_companies_from_csv(input_csv, company_column)
    if not companies:
        print("✗ 未能读取到企业列表")
        print("请检查CSV文件格式和列名是否正确")
        return
    
    print(f"共需爬取 {len(companies)} 个企业信息\n")
    
    # 定义字段名（用于实时保存）
    fieldnames = [
        '搜索名称', '公司名称', '状态', '法定代表人', '注册资本', 
        '成立日期', '统一社会信用代码', '电话', '邮箱', '地址', 
        '风险信息', '提取时间'
    ]
    
    # 初始化爬虫
    crawler = None
    try:
        crawler = TianYanChaCrawler(headless=headless)
        
        # 爬取数据
        success_count = 0
        failed_count = 0
        
        print(f"开始爬取，结果将实时保存到: {output_csv}\n")
        
        for i, company in enumerate(companies, 1):
            print(f"[{i}/{len(companies)}] ", end='')
            
            # 重试机制
            result = None
            for retry in range(max_retries):
                try:
                    result = crawler.search_company(company)
                    if result:
                        break
                    elif retry < max_retries - 1:
                        print(f"  重试 {retry + 1}/{max_retries}...")
                        time.sleep(2)
                except Exception as e:
                    print(f"  ⚠ 搜索出错: {e}")
                    if retry < max_retries - 1:
                        time.sleep(2)
            
            # 准备保存的数据
            if result:
                save_row = result
                success_count += 1
            else:
                # 即使失败也保存一条记录
                save_row = {
                    '搜索名称': company,
                    '公司名称': '',
                    '状态': '未找到',
                    '法定代表人': '',
                    '注册资本': '',
                    '成立日期': '',
                    '统一社会信用代码': '',
                    '电话': '',
                    '邮箱': '',
                    '地址': '',
                    '风险信息': '',
                    '提取时间': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                failed_count += 1
            
            # 实时保存到CSV文件
            if append_to_csv(save_row, output_csv, fieldnames):
                print(f"  ✓ 已保存")
            else:
                print(f"  ⚠ 保存失败")
            
            # 延迟，避免请求过快
            if i < len(companies):
                time.sleep(delay_between_requests)
        
        # 最终统计
        print()
        print("=" * 60)
        print(f"爬取完成！")
        print(f"成功: {success_count} 个")
        print(f"失败: {failed_count} 个")
        print(f"总计: {len(companies)} 个")
        print(f"结果已保存到: {output_csv}")
        print("=" * 60)
        
    except KeyboardInterrupt:
        print("\n\n⚠ 用户中断程序")
        print(f"已保存的数据位于: {output_csv}")
    except Exception as e:
        print(f"\n✗ 程序运行出错: {e}")
        import traceback
        traceback.print_exc()
        if Path(output_csv).exists():
            print(f"已保存的数据位于: {output_csv}")
    finally:
        if crawler:
            try:
                crawler.close()
            except:
                pass


def test_structured_extraction():
    """测试结构化数据提取功能"""
    print("测试结构化数据提取功能...")

    # 创建模拟天眼查搜索结果的HTML页面
    test_html = """
    <html>
    <head><title>Test TianYanCha</title></head>
    <body>
        <div class="index_search-item-center__Q2ai5 index_search-item-center-nsearch__YOUVe">
            <div class="index_header__x2QZ3">
                <div class="index_name__qEdWi">
                    <a class="index_alink__zcia5 link-click" href="https://www.tianyancha.com/company/3297253056" target="_blank">
                        <span><em>郑州乐不可吱文化传媒有限公司</em></span>
                    </a>
                </div>
                <span class="index_tag-status__sae3i">
                    <span class="index_tag-btn__hb6Lc index_hide-arrow__Ph6F7" style="border:0.5px solid rgba(8, 153, 68, 0.1);color:#089944;background:#E9FCF1;font-size:12px">存续</span>
                </span>
            </div>
            <div class="index_tag-list-board__Yy7L7">
                <span class="index_tag-btn__hb6Lc index_hide-arrow__Ph6F7 index_tag-item__9dloe" style="border:0.5px solid rgba(0, 132, 255, 0.1);color:#0084FF;background:#E8F4FF;font-size:12px">小微企业</span>
            </div>
            <div class="index_info-row__xbtyD index_info-row-wrap__6Klhw">
                <div class="index_info-col__UVcZb">法定代表人：<span><span><a class="link-click" href="https://www.tianyancha.com/human/1925703146-c3297253056" target="_blank"><span>张德忍</span></a></span></span></div>
                <div class="index_info-col__UVcZb">注册资本：<span title="100万人民币" class="index_value__Pl0Nh">100万人民币</span></div>
                <div class="index_info-col__UVcZb">成立日期：<span class="index_value__Pl0Nh" title="2016-08-09 00:00:00.0">2016-08-09</span></div>
                <div class="index_info-col__UVcZb index_credit-code__kWuDZ">统一社会信用代码：<span class="index_value__Pl0Nh" title="91410100MA3XCJXW1U">91410100MA3XCJXW1U</span></div>
            </div>
            <div class="index_contact-row__iYUn6">
                <div class="index_contact-col__7AboU"><span class="index_label__XvMCM">电话：</span><span class="index_value__Pl0Nh"><span>18638522261</span></span></div>
                <div class="index_contact-col__7AboU"><span class="index_label__XvMCM">邮箱：</span><a href="mailto:18638522261@163.com" class="index_common-link__LzdEO">18638522261@163.com</a></div>
            </div>
            <div class="index_contact-row__iYUn6">
                <div class="index_contact-col__7AboU index_address__mHjQD"><span class="index_label__XvMCM">地址：</span><span class="index_value__Pl0Nh">河南省郑州市二七区淮河路街道嵩山路航海路交叉口西北角东方大厦（A座）13楼1310室</span></div>
            </div>
            <div class="index_search-item-risk-row__vjv5w">
                <div class="index_search-risk-label__E6PTr">
                    <div class="index_risk-count__zyBjB"><em>10</em>条周边风险</div>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    # 保存到临时文件
    with open('test_tianyancha.html', 'w', encoding='utf-8') as f:
        f.write(test_html)

    try:
        # 初始化浏览器
        crawler = TianYanChaCrawler(headless=True)

        # 打开测试页面
        import os
        test_url = f"file://{os.path.abspath('test_tianyancha.html')}"
        crawler.driver.get(test_url)

        # 测试结构化提取
        result = crawler._extract_company_info("郑州乐不可吱文化传媒有限公司")

        if result:
            print("✓ 结构化提取成功")
            print("提取结果:")
            for key, value in result.items():
                if value:  # 只显示有值的字段
                    print(f"  {key}: {value}")
            return True
        else:
            print("✗ 结构化提取失败")
            return False

    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        if 'crawler' in locals():
            crawler.close()
        # 清理临时文件
        try:
            os.remove('test_tianyancha.html')
        except:
            pass


def test_search_input_clearing():
    """测试搜索框清空功能"""
    print("测试搜索框清空功能...")

    # 创建一个简单的HTML页面来测试输入框清空
    test_html = """
    <html>
    <head><title>Test Page</title></head>
    <body>
        <input type="text" id="test-input" value="初始值">
        <button onclick="alert('搜索')">搜索</button>
    </body>
    </html>
    """

    # 保存到临时文件
    with open('test_input.html', 'w', encoding='utf-8') as f:
        f.write(test_html)

    try:
        # 初始化浏览器
        crawler = TianYanChaCrawler(headless=True)

        # 打开测试页面
        import os
        test_url = f"file://{os.path.abspath('test_input.html')}"
        crawler.driver.get(test_url)

        # 找到输入框
        input_element = crawler.driver.find_element(By.ID, "test-input")

        print(f"初始值: '{input_element.get_attribute('value')}'")

        # 测试清空功能（模拟company_name = "测试公司"）
        company_name = "测试公司"

        # 使用修改后的清空逻辑
        try:
            # 方法1: 使用clear()方法
            input_element.clear()
            time.sleep(0.5)

            # 方法2: 如果clear()不工作，使用Ctrl+A + Delete
            from selenium.webdriver.common.keys import Keys
            input_element.send_keys(Keys.CONTROL, 'a')  # 全选
            time.sleep(0.1)
            input_element.send_keys(Keys.DELETE)  # 删除
            time.sleep(0.5)

            # 方法3: 再次确认清空
            current_value = input_element.get_attribute('value')
            if current_value:
                # 如果还有内容，强制设置为空
                crawler.driver.execute_script("arguments[0].value = '';", input_element)
                time.sleep(0.5)

        except Exception as e:
            print(f"  ⚠ 清空搜索框时出错: {e}")
            # 最后尝试使用JavaScript清空
            try:
                crawler.driver.execute_script("arguments[0].value = '';", input_element)
                time.sleep(0.5)
            except:
                pass

        # 输入新内容
        input_element.send_keys(company_name)
        time.sleep(0.5)

        final_value = input_element.get_attribute('value')
        print(f"最终值: '{final_value}'")

        if final_value == company_name:
            print("✓ 搜索框清空功能正常")
            return True
        else:
            print(f"✗ 搜索框清空功能异常，期望: '{company_name}'，实际: '{final_value}'")
            return False

    except Exception as e:
        print(f"测试失败: {e}")
        return False
    finally:
        if 'crawler' in locals():
            crawler.close()
        # 清理临时文件
        try:
            os.remove('test_input.html')
        except:
            pass


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        test_search_input_clearing()
    else:
        main()

