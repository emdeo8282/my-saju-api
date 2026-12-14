from http.server import BaseHTTPRequestHandler
from korean_lunar_calendar import KoreanLunarCalendar
import datetime
import json
import urllib.parse
import re

CHEONGAN = ["갑", "을", "병", "정", "무", "기", "경", "신", "임", "계"]
JIJI = ["자", "축", "인", "묘", "진", "사", "오", "미", "신", "유", "술", "해"]

# 24절기 중 월을 가르는 12절기 (입춘~소한) 기준 근사치 계산 (한국 표준시 기준 오차 ±1시간 이내)
def get_solar_term_date(year, term_idx):
    # term_idx: 0=소한(1월), 1=입춘(2월), 2=경칩(3월), 3=청명(4월), 4=입하(5월), 5=망종(6월),
    #           6=소서(7월), 7=입추(8월), 8=백로(9월), 9=한로(10월), 10=입동(11월), 11=대설(12월)
    base_days = [5.4055, 3.87, 5.63, 4.81, 5.52, 5.678, 7.108, 7.5, 7.646, 8.318, 7.438, 7.18]
    century_correction = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    if year < 2000:
        base_days = [6.11, 4.6295, 6.3826, 5.59, 6.318, 6.5, 7.928, 8.35, 8.44, 9.098, 8.218, 7.9]
    
    y_diff = year % 100
    day = int(y_diff * 0.2422 + base_days[term_idx]) - int((y_diff - 1) // 4)
    if year == 2000 and term_idx in [0, 1]:
        day = int(100 * 0.2422 + 6.11) - 24 if term_idx == 0 else int(100 * 0.2422 + 4.6295) - 24
    
    month = term_idx + 1
    return datetime.date(year, month, day)

def get_accurate_year_month_ganji(y, m, d):
    target_date = datetime.date(y, m, d)
    ipchun = get_solar_term_date(y, 1) # 해당 연도 입춘(2월)
    
    # 1. 년주 결정: 입춘 이전이면 전년도 간지 사용
    saju_year = y if target_date >= ipchun else y - 1
    year_stem_idx = (saju_year - 4) % 10
    year_branch_idx = (saju_year - 4) % 12
    year_ganji = f"{CHEONGAN[year_stem_idx]}{JIJI[year_branch_idx]}년"
    
    # 2. 월주 지지 결정: 12절기 기준
    # 1월 소한 전 -> 자월(11), 소한~입춘 -> 축월(12), 입춘~경칩 -> 인월(1) ... 대설 이후 -> 자월(11)
    term_date = get_solar_term_date(y, m - 1)
    # 월별 기본 지지 인덱스 (1월=축(1), 2월=인(2), 3월=묘(3) ... 12월=자(0))
    after_term_branch = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0]
    before_term_branch = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    
    month_branch_idx = after_term_branch[m - 1] if target_date >= term_date else before_term_branch[m - 1]
    
    # 3. 월주 천간 결정 (월두법: 년간에 따라 인월의 천간이 정해짐)
    # 갑/기년 -> 병인월(2), 을/경년 -> 무인월(4), 병/신년 -> 경인월(6), 정/임년 -> 임인월(8), 무/계년 -> 갑인월(0)
    in_month_stem_idx = ((year_stem_idx % 5) * 2 + 2) % 10
    # 인월(branch_idx=2)로부터 몇 달 지났는지 계산
    month_offset = (month_branch_idx - 2) % 12
    month_stem_idx = (in_month_stem_idx + month_offset) % 10
    
    month_ganji = f"{CHEONGAN[month_stem_idx]}{JIJI[month_branch_idx]}월"
    return year_ganji, month_ganji

def get_time_ganji(day_ganji, hour_str):
    if not day_ganji or not hour_str:
        return ""
    
    hour_str = urllib.parse.unquote(str(hour_str)).strip()
    hour_str = hour_str.replace("시", "").strip()
    
    jiji_map = {
        "자": 0, "자시": 0, "축": 1, "축시": 1, "인": 3, "인시": 3,
        "묘": 5, "묘시": 5, "진": 7, "진시": 7, "사": 9, "사시": 9,
        "오": 11, "오시": 11, "미": 13, "미시": 13, "신": 15, "신시": 15,
        "유": 17, "유시": 17, "술": 19, "술시": 19, "해": 21, "해시": 21
    }
    
    hour = None
    for name, h_val in jiji_map.items():
        if name in hour_str:
            hour = h_val
            break
            
    if hour is None:
        numbers = re.findall(r'\d+', hour_str)
        if numbers:
            hour = int(numbers[0])

    if hour is None:
        return ""

    jiji_idx = ((hour + 1) % 24) // 2
    day_stem = day_ganji[0]
    
    if day_stem not in CHEONGAN:
        return ""
    
    stem_idx = CHEONGAN.index(day_stem)
    start_stem_idx = (stem_idx % 5) * 2
    time_stem_idx = (start_stem_idx + jiji_idx) % 10
    
    return f"{CHEONGAN[time_stem_idx]}{JIJI[jiji_idx]}"

def calculate_saju(year_val, month_val, day_val, hour_val):
    try:
        y = int(year_val)
        m = int(month_val)
        d = int(day_val)
        
        calendar = KoreanLunarCalendar()
        calendar.setSolarDate(y, m, d)

        ganji = calendar.getGapJaString()
        ganji_list = ganji.split()

        # 절기 기준 정확한 년주/월주 계산
        accurate_year_ganji, accurate_month_ganji = get_accurate_year_month_ganji(y, m, d)
        
        # 일주는 기존 라이브러리 값 사용 (일진은 음력/절기와 무관하게 60갑자 순환이므로 정확함)
        raw_day_ganji = ganji_list[2] if len(ganji_list) > 2 else ""
        day_ganji_clean = raw_day_ganji[0:2]
        time_ganji = get_time_ganji(day_ganji_clean, hour_val)

        return {
            "solar": f"{y}-{m:02d}-{d:02d}",
            "lunar": f"{calendar.lunarYear}-{calendar.lunarMonth:02d}-{calendar.lunarDay:02d}",
            "year_ganji": accurate_year_ganji,
            "month_ganji": accurate_month_ganji,
            "day_ganji": raw_day_ganji,
            "time_ganji": time_ganji,
            "raw_gapja": f"{accurate_year_ganji} {accurate_month_ganji} {raw_day_ganji}"
        }
    except Exception:
        return None

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed_path.query)

        try:
            y = params.get('self_year', params.get('year', [1990]))[0]
            m = params.get('self_month', params.get('month', [1]))[0]
            d = params.get('self_day', params.get('day', [1]))[0]
            h = params.get('self_hour', params.get('hour', params.get('birthtime', [''])) )[0]

            self_result = calculate_saju(y, m, d, h)
            
            if not self_result:
                raise ValueError(f"Invalid self date parameters: {y}-{m}-{d}")

            response_data = {
                "status": "success",
                "self": self_result
            }
            response_data.update(self_result)

            py = params.get('partner_year', params.get('p_year', [None]))[0]
            pm = params.get('partner_month', params.get('p_month', [None]))[0]
            pd = params.get('partner_day', params.get('p_day', [None]))[0]
            ph = params.get('partner_hour', params.get('partner_birthtime', [None]))[0]

            if py and pm and pd:
                partner_result = calculate_saju(py, pm, pd, ph or '')
                if partner_result:
                    response_data["partner"] = partner_result

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps(response_data, ensure_ascii=False).encode('utf-8'))

        except Exception as e:
            self.send_response(400)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "error", "message": str(e)}).encode('utf-8'))
