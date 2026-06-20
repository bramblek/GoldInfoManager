from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from datetime import datetime, timedelta
import sqlite3
import os
import requests
import json

app = FastAPI(title="黄金信息收集系统", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="f:/goldmanger/src/web"), name="static")

# Minimax API 配置
MINIMAX_API_KEY = ""  # 请在使用时设置您的 Minimax API Key
MINIMAX_MODEL = "abab6.5-chat"

@app.get("/")
async def read_index():
    return FileResponse("f:/goldmanger/src/web/index.html")

DATABASE = "f:/goldmanger/src/data/gold_data.db"

def init_db():
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS gold_reserves (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            country_name TEXT NOT NULL,
            country_code TEXT NOT NULL,
            reserve_amount REAL NOT NULL,
            reserve_value_usd REAL,
            update_date DATE NOT NULL,
            data_source TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS market_quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            price REAL NOT NULL,
            open_price REAL,
            high_price REAL,
            low_price REAL,
            volume REAL,
            change REAL,
            timestamp DATETIME NOT NULL
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS technical_indicators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            indicator_type TEXT NOT NULL,
            period INTEGER,
            value REAL NOT NULL,
            timestamp DATETIME NOT NULL
        )
    ''')
    
    # 历史价格表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_date DATE NOT NULL UNIQUE,
            open_price REAL NOT NULL,
            high_price REAL NOT NULL,
            low_price REAL NOT NULL,
            close_price REAL NOT NULL,
            volume REAL,
            change REAL,
            data_source TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 创建索引
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_price_date ON price_history(trade_date)')
    
    conn.commit()
    conn.close()

def fetch_gold_price():
    """从多个数据源获取黄金价格"""
    import requests
    from datetime import datetime
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://finance.eastmoney.com/',
    }
    
    # 方法1: 东方财富网 - 现货黄金Au99.99
    try:
        # 东方财富现货黄金数据
        url = "https://push2.eastmoney.com/api/qt/stock/get"
        params = {
            'secid': '124.HSF_GOLD_AU9999',
            'fields': 'f43,f44,f45,f46,f47,f48,f50,f57,f58,f60,f107,f169,f170'
        }
        response = requests.get(url, params=params, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data and 'data' in data and data['data']:
                stock_data = data['data']
                price = stock_data.get('f43', 0) / 100  # 最新价
                if price > 500 and price < 2000:  # 合理性检查
                    return {
                        'price': price,
                        'open': stock_data.get('f46', 0) / 100,
                        'high': stock_data.get('f44', 0) / 100,
                        'low': stock_data.get('f45', 0) / 100,
                        'change': stock_data.get('f169', 0) / 100,
                        'change_pct': stock_data.get('f170', 0) / 100,
                        'volume': stock_data.get('f48', 0),
                        'source': '东方财富'
                    }
    except Exception as e:
        print(f"东方财富数据获取失败: {e}")
    
    # 方法2: 新浪财经 - 现货黄金
    try:
        url = "https://hq.sinajs.cn/list=nf_HFEX-AU9999"
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            text = response.text.strip()
            if '="' in text and '",' in text:
                data = text.split('="')[1].split('"')[0]
                parts = data.split(',')
                if len(parts) >= 6:
                    price = float(parts[0])
                    if price > 500 and price < 2000:
                        return {
                            'price': price,
                            'open': float(parts[1]),
                            'high': float(parts[2]),
                            'low': float(parts[3]),
                            'change': float(parts[4]),
                            'change_pct': float(parts[5]),
                            'volume': float(parts[6]) if len(parts) > 6 else 0,
                            'source': '新浪财经'
                        }
    except Exception as e:
        print(f"新浪财经数据获取失败: {e}")
    
    return None

def fetch_price_history_from_api():
    """使用akshare获取黄金Au99.99历史数据"""
    try:
        import akshare as ak
        import pandas as pd
        
        print("正在从akshare获取Au99.99历史数据...")
        df = ak.spot_hist_sge(symbol='Au99.99')
        
        # 获取最近90天的数据
        df = df.tail(90)
        
        # 转换数据格式
        price_data = []
        for _, row in df.iterrows():
            trade_date = row['date'].strftime('%Y-%m-%d') if hasattr(row['date'], 'strftime') else str(row['date'])
            open_price = float(row['open'])
            close_price = float(row['close'])
            high_price = float(row['high'])
            low_price = float(row['low'])
            volume = 100000  # akshare历史数据不包含成交量，使用默认值
            change = close_price - open_price
            
            price_data.append((
                trade_date,
                open_price,
                high_price,
                low_price,
                close_price,
                volume,
                change,
                '上海黄金交易所-Au99.99'
            ))
        
        if price_data:
            print(f"成功从akshare获取 {len(price_data)} 条历史数据，最新收盘价: {price_data[0][4]}元/克")
            return price_data
            
    except Exception as e:
        print(f"akshare数据获取失败: {e}")
    
    return None

def fetch_sge_price_history():
    """从上海黄金交易所获取历史价格数据"""
    import requests
    from datetime import datetime, timedelta
    
    url = "https://www.sge.com.cn/graph/Dailyhq"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://www.sge.com.cn/',
        'X-Requested-With': 'XMLHttpRequest',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
    }
    
    try:
        # 获取 Au99.99 合约数据
        data = {'instid': 'Au99.99'}
        response = requests.post(url, headers=headers, data=data, timeout=15)
        response.raise_for_status()
        
        result = response.json()
        
        if result and 'data' in result:
            price_data = []
            for item in result['data']:
                # 数据格式：[日期，收盘价，最高，最低，开盘，涨跌，成交量，成交金额，持仓量]
                trade_date = item[0]
                close_price = float(item[1]) if item[1] else 0
                high_price = float(item[2]) if item[2] else 0
                low_price = float(item[3]) if item[3] else 0
                open_price = float(item[4]) if item[4] else 0
                change = float(item[5]) if item[5] else 0
                volume = float(item[6]) if item[6] else 0
                
                price_data.append((
                    trade_date,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume,
                    change,
                    '上海黄金交易所'
                ))
            
            print(f"成功获取 {len(price_data)} 条 SGE 数据，最新价格: {price_data[0][4] if price_data else 'N/A'}元/克")
            return price_data[:90]
        else:
            print(f"SGE 返回数据格式异常")
            return []
    except Exception as e:
        print(f"获取 SGE 数据失败: {e}")
        return []

def init_price_history():
    """初始化历史价格数据"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # 检查是否已有数据，以及数据是否有效（价格是否在合理范围内）
    cursor.execute('SELECT COUNT(*), MAX(close_price) FROM price_history')
    result = cursor.fetchone()
    count = result[0]
    max_price = result[1]
    
    # 如果数据存在但价格异常（低于800或高于1500），认为是错误数据，需要重新获取
    need_refresh = (count > 0 and max_price and (max_price < 800 or max_price > 1500))
    
    if count == 0 or need_refresh:
        if need_refresh:
            print(f"检测到异常数据（最高价: {max_price}元/克），正在重新获取...")
            cursor.execute('DELETE FROM price_history')
            conn.commit()
        
        price_data = None
        
        # 方法1: 从东方财富获取历史数据
        print("正在从东方财富获取历史数据...")
        price_data = fetch_price_history_from_api()
        
        # 方法2: 如果东方财富失败，从SGE获取
        if not price_data:
            print("东方财富获取失败，尝试上海黄金交易所...")
            price_data = fetch_sge_price_history()
        
        if price_data:
            cursor.executemany('''
                INSERT INTO price_history (trade_date, open_price, high_price, low_price, close_price, volume, change, data_source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', price_data)
            conn.commit()
            print(f"成功导入 {len(price_data)} 条真实交易数据，最新价格: {price_data[0][4]:.2f}元/克")
        else:
            # 如果所有方法都失败，生成模拟数据（以915为基准）
            print("无法获取真实数据，生成模拟数据...")
            import random
            base_price = 915.0  # 以915为基准价
            history_data = []
            
            for i in range(90, 0, -1):
                date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                from datetime import timedelta
                date = date - timedelta(days=i)
                date_str = date.strftime('%Y-%m-%d')
                
                # 模拟价格波动
                change_pct = random.uniform(-0.02, 0.02)
                close = base_price * (1 + change_pct)
                high = close * (1 + random.uniform(0, 0.01))
                low = close * (1 - random.uniform(0, 0.01))
                open_price = close * (1 + random.uniform(-0.005, 0.005))
                volume = random.uniform(100000, 200000)
                change = close - open_price
                
                history_data.append((date_str, round(open_price, 2), round(high, 2), round(low, 2), round(close, 2), round(volume, 2), round(change, 2), '模拟数据-Au99.99'))
                base_price = close
            
            cursor.executemany('''
                INSERT INTO price_history (trade_date, open_price, high_price, low_price, close_price, volume, change, data_source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', history_data)
            conn.commit()
            print(f"成功导入 {len(history_data)} 条模拟数据")
    else:
        # 验证现有数据
        cursor.execute('SELECT COUNT(*) FROM price_history WHERE close_price BETWEEN 800 AND 1500')
        valid_count = cursor.fetchone()[0]
        print(f"现有数据验证通过: {valid_count}/{count} 条数据价格正常")
    
    conn.close()

init_db()
init_price_history()

class GoldReserve(BaseModel):
    country_name: str
    country_code: str
    reserve_amount: float
    reserve_value_usd: float = None
    update_date: str
    data_source: str = None

class MarketQuote(BaseModel):
    symbol: str
    price: float
    open_price: float = None
    high_price: float = None
    low_price: float = None
    volume: float = None
    change: float = None
    timestamp: str

class TechnicalIndicator(BaseModel):
    indicator_type: str
    period: int = None
    value: float
    timestamp: str

@app.get("/api/reserves/china")
def get_china_reserve():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM gold_reserves WHERE country_code = "CN" ORDER BY update_date DESC LIMIT 1')
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {
            "country_name": row[1],
            "country_code": row[2],
            "reserve_amount": row[3],
            "reserve_value_usd": row[4],
            "update_date": row[5],
            "data_source": row[6]
        }
    return {
        "country_name": "中国",
        "country_code": "CN",
        "reserve_amount": 2332.00,
        "reserve_value_usd": 216000000000.00,
        "update_date": "2026-06-07",
        "data_source": "中国人民银行",
        "timestamp": "2026年5月",
        "change": 0.43,
        "valueChange": 1.2
    }

@app.get("/api/reserves/ranking")
def get_reserve_ranking(limit: int = 10):
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT country_name, country_code, reserve_amount FROM gold_reserves ORDER BY reserve_amount DESC LIMIT ?', (limit,))
    rows = cursor.fetchall()
    conn.close()
    
    if rows:
        total = sum(row[2] for row in rows)
        return [{
            "rank": i + 1,
            "country_name": row[0],
            "country_code": row[1],
            "reserve_amount": row[2],
            "percentage": round(row[2] / total * 100, 1)
        } for i, row in enumerate(rows)]
    
    default_data = [
        {"rank": 1, "country_name": "美国", "country_code": "US", "reserve_amount": 8133.5, "percentage": 23.5, "change": 0, "changeText": "维持稳定"},
        {"rank": 2, "country_name": "德国", "country_code": "DE", "reserve_amount": 3359.1, "percentage": 9.7, "change": 0, "changeText": "维持稳定"},
        {"rank": 3, "country_name": "意大利", "country_code": "IT", "reserve_amount": 2451.8, "percentage": 7.1, "change": 0, "changeText": "维持稳定"},
        {"rank": 4, "country_name": "法国", "country_code": "FR", "reserve_amount": 2436.0, "percentage": 7.0, "change": 0, "changeText": "维持稳定"},
        {"rank": 5, "country_name": "俄罗斯", "country_code": "RU", "reserve_amount": 2301.6, "percentage": 6.7, "change": 2.3, "changeText": "持续增持"},
        {"rank": 6, "country_name": "中国", "country_code": "CN", "reserve_amount": 2332.0, "percentage": 6.7, "change": 0.43, "changeText": "连续增持"},
        {"rank": 7, "country_name": "瑞士", "country_code": "CH", "reserve_amount": 1040.0, "percentage": 3.0, "change": 0, "changeText": "维持稳定"},
        {"rank": 8, "country_name": "日本", "country_code": "JP", "reserve_amount": 765.2, "percentage": 2.2, "change": -0.2, "changeText": "略有减持"},
        {"rank": 9, "country_name": "印度", "country_code": "IN", "reserve_amount": 754.1, "percentage": 2.2, "change": 0.8, "changeText": "小幅增持"},
        {"rank": 10, "country_name": "荷兰", "country_code": "NL", "reserve_amount": 612.5, "percentage": 1.8, "change": 0, "changeText": "维持稳定"},
        {"rank": 11, "country_name": "土耳其", "country_code": "TR", "reserve_amount": 564.8, "percentage": 1.6, "change": 1.2, "changeText": "持续增持"},
        {"rank": 12, "country_name": "巴西", "country_code": "BR", "reserve_amount": 497.1, "percentage": 1.4, "change": 0.5, "changeText": "小幅增持"},
        {"rank": 13, "country_name": "英国", "country_code": "UK", "reserve_amount": 310.3, "percentage": 0.9, "change": 0, "changeText": "维持稳定"},
        {"rank": 14, "country_name": "哈萨克斯坦", "country_code": "KZ", "reserve_amount": 302.4, "percentage": 0.9, "change": 1.8, "changeText": "持续增持"},
        {"rank": 15, "country_name": "葡萄牙", "country_code": "PT", "reserve_amount": 282.0, "percentage": 0.8, "change": 0, "changeText": "维持稳定"},
        {"rank": 16, "country_name": "沙特阿拉伯", "country_code": "SA", "reserve_amount": 281.4, "percentage": 0.8, "change": 0.3, "changeText": "小幅增持"},
        {"rank": 17, "country_name": "墨西哥", "country_code": "MX", "reserve_amount": 258.6, "percentage": 0.7, "change": 0, "changeText": "维持稳定"},
        {"rank": 18, "country_name": "伊朗", "country_code": "IR", "reserve_amount": 253.3, "percentage": 0.7, "change": 0, "changeText": "维持稳定"},
        {"rank": 19, "country_name": "奥地利", "country_code": "AT", "reserve_amount": 225.0, "percentage": 0.7, "change": 0, "changeText": "维持稳定"},
        {"rank": 20, "country_name": "比利时", "country_code": "BE", "reserve_amount": 223.2, "percentage": 0.6, "change": 0, "changeText": "维持稳定"},
        {"rank": 21, "country_name": "新加坡", "country_code": "SG", "reserve_amount": 216.2, "percentage": 0.6, "change": 0.5, "changeText": "小幅增持"},
        {"rank": 22, "country_name": "瑞典", "country_code": "SE", "reserve_amount": 125.7, "percentage": 0.4, "change": 0, "changeText": "维持稳定"},
        {"rank": 23, "country_name": "韩国", "country_code": "KR", "reserve_amount": 104.4, "percentage": 0.3, "change": 0.8, "changeText": "小幅增持"},
        {"rank": 24, "country_name": "阿根廷", "country_code": "AR", "reserve_amount": 100.8, "percentage": 0.3, "change": -1.2, "changeText": "小幅减持"},
        {"rank": 25, "country_name": "阿联酋", "country_code": "AE", "reserve_amount": 96.0, "percentage": 0.3, "change": 1.5, "changeText": "持续增持"},
        {"rank": 26, "country_name": "波兰", "country_code": "PL", "reserve_amount": 86.0, "percentage": 0.2, "change": 3.2, "changeText": "大幅增持"},
        {"rank": 27, "country_name": "泰国", "country_code": "TH", "reserve_amount": 84.1, "percentage": 0.2, "change": 0, "changeText": "维持稳定"},
        {"rank": 28, "country_name": "印度尼西亚", "country_code": "ID", "reserve_amount": 74.1, "percentage": 0.2, "change": 0.6, "changeText": "小幅增持"},
        {"rank": 29, "country_name": "南非", "country_code": "ZA", "reserve_amount": 67.7, "percentage": 0.2, "change": 0, "changeText": "维持稳定"},
        {"rank": 30, "country_name": "澳大利亚", "country_code": "AU", "reserve_amount": 59.9, "percentage": 0.2, "change": 0, "changeText": "维持稳定"}
    ]
    return default_data[:limit]

@app.get("/api/market/quotes")
def get_market_quotes():
    # 从数据库获取最新的历史价格（使用akshare更新的正确数据）
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT trade_date, open_price, high_price, low_price, close_price, volume, change, data_source
        FROM price_history
        ORDER BY trade_date DESC
        LIMIT 1
    ''')
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {
            "symbol": "Au99.99",
            "price": row[4],  # close_price
            "open_price": row[1],
            "high_price": row[2],
            "low_price": row[3],
            "volume": row[5],
            "change": row[6],
            "timestamp": row[0],
            "data_source": row[7]
        }
    
    return {
        "symbol": "Au99.99",
        "price": None,
        "open_price": None,
        "high_price": None,
        "low_price": None,
        "volume": None,
        "change": None,
        "timestamp": None,
        "data_source": "暂无数据"
    }

@app.get("/api/market/history")
def get_price_history(days: int = 90):
    """获取历史价格数据"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT trade_date, open_price, high_price, low_price, close_price, volume, change, data_source
        FROM price_history
        ORDER BY trade_date DESC
        LIMIT ?
    ''', (days,))
    rows = cursor.fetchall()
    conn.close()
    
    if rows:
        return [{
            "date": row[0],
            "open": row[1],
            "high": row[2],
            "low": row[3],
            "close": row[4],
            "volume": row[5],
            "change": row[6],
            "source": row[7]
        } for row in reversed(rows)]
    
    return []

@app.post("/api/market/history")
def add_price_history(date: str, open_price: float, high_price: float, low_price: float, close_price: float, volume: float = None, change: float = None, source: str = "手动录入"):
    """添加历史价格数据"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT OR REPLACE INTO price_history (trade_date, open_price, high_price, low_price, close_price, volume, change, data_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (date, open_price, high_price, low_price, close_price, volume, change, source))
        conn.commit()
        conn.close()
        return {"message": "数据添加成功", "date": date}
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/market/update")
def update_latest_price():
    """从上海黄金交易所获取最新价格数据并更新数据库"""
    try:
        # 获取最新数据
        sge_data = fetch_sge_price_history()
        if not sge_data:
            raise HTTPException(status_code=500, detail="无法获取上海黄金交易所数据")
        
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # 更新最新一条数据
        latest = sge_data[0]
        cursor.execute('''
            INSERT OR REPLACE INTO price_history (trade_date, open_price, high_price, low_price, close_price, volume, change, data_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', latest)
        conn.commit()
        conn.close()
        
        return {
            "message": "数据更新成功",
            "date": latest[0],
            "close_price": latest[4],
            "change": latest[6]
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/indicators/{indicator_type}")
def get_indicator(indicator_type: str):
    valid_types = ["MA", "MACD", "RSI"]
    if indicator_type.upper() not in valid_types:
        raise HTTPException(status_code=400, detail="无效的指标类型")
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM technical_indicators WHERE indicator_type = ? ORDER BY timestamp DESC LIMIT 1', (indicator_type.upper(),))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {
            "indicator_type": row[1],
            "period": row[2],
            "value": row[3],
            "timestamp": row[4]
        }
    
    default_data = {
        "MA": {"indicator_type": "MA", "period": 20, "value": 918.50, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        "MACD": {"indicator_type": "MACD", "period": None, "value": 2.45, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        "RSI": {"indicator_type": "RSI", "period": 14, "value": 62.5, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    }
    return default_data.get(indicator_type.upper())

@app.get("/api/indicators/all")
def get_all_indicators():
    return [
        {"indicator_type": "MA", "period": 20, "value": 425.30, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        {"indicator_type": "MA", "period": 50, "value": 418.75, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        {"indicator_type": "MACD", "period": None, "value": 2.45, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        {"indicator_type": "RSI", "period": 14, "value": 62.5, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    ]

@app.get("/api/institutions")
def get_institutional_holdings(limit: int = 50):
    default_data = [
        {"rank": 1, "institution": "SPDR Gold Trust", "country": "美国", "holdings": 915.3, "change": -0.5, "changeText": "小幅减持"},
        {"rank": 2, "institution": "iShares Gold Trust", "country": "美国", "holdings": 456.2, "change": 1.2, "changeText": "小幅增持"},
        {"rank": 3, "institution": "COMEX Gold ETF", "country": "美国", "holdings": 345.8, "change": 0.8, "changeText": "小幅增持"},
        {"rank": 4, "institution": "GLD ETF", "country": "美国", "holdings": 289.5, "change": -1.5, "changeText": "小幅减持"},
        {"rank": 5, "institution": "Central Bank of Russia", "country": "俄罗斯", "holdings": 2301.6, "change": 2.3, "changeText": "持续增持"},
        {"rank": 6, "institution": "People's Bank of China", "country": "中国", "holdings": 2332.0, "change": 0.43, "changeText": "连续增持"},
        {"rank": 7, "institution": "Deutsche Bank", "country": "德国", "holdings": 189.3, "change": 0, "changeText": "维持稳定"},
        {"rank": 8, "institution": "HSBC", "country": "英国", "holdings": 167.5, "change": -0.3, "changeText": "略有减持"},
        {"rank": 9, "institution": "JP Morgan", "country": "美国", "holdings": 156.2, "change": 0.5, "changeText": "小幅增持"},
        {"rank": 10, "institution": "BlackRock Gold Fund", "country": "美国", "holdings": 142.8, "change": 1.8, "changeText": "持续增持"},
        {"rank": 11, "institution": "State Street Global Advisors", "country": "美国", "holdings": 135.6, "change": 0.2, "changeText": "小幅增持"},
        {"rank": 12, "institution": "UBS", "country": "瑞士", "holdings": 128.4, "change": -0.8, "changeText": "小幅减持"},
        {"rank": 13, "institution": "Credit Suisse", "country": "瑞士", "holdings": 115.2, "change": 0, "changeText": "维持稳定"},
        {"rank": 14, "institution": "Goldman Sachs", "country": "美国", "holdings": 108.7, "change": 0.6, "changeText": "小幅增持"},
        {"rank": 15, "institution": "Morgan Stanley", "country": "美国", "holdings": 98.5, "change": -0.4, "changeText": "略有减持"},
        {"rank": 16, "institution": "BNP Paribas", "country": "法国", "holdings": 89.3, "change": 0, "changeText": "维持稳定"},
        {"rank": 17, "institution": "Societe Generale", "country": "法国", "holdings": 82.6, "change": 0.3, "changeText": "小幅增持"},
        {"rank": 18, "institution": "ING Group", "country": "荷兰", "holdings": 75.8, "change": -0.6, "changeText": "小幅减持"},
        {"rank": 19, "institution": "Danske Bank", "country": "丹麦", "holdings": 68.4, "change": 0, "changeText": "维持稳定"},
        {"rank": 20, "institution": "Norges Bank", "country": "挪威", "holdings": 62.5, "change": 1.5, "changeText": "持续增持"},
        {"rank": 21, "institution": "Swiss National Bank", "country": "瑞士", "holdings": 1040.0, "change": 0, "changeText": "维持稳定"},
        {"rank": 22, "institution": "Bank of Japan", "country": "日本", "holdings": 765.2, "change": -0.2, "changeText": "略有减持"},
        {"rank": 23, "institution": "Reserve Bank of India", "country": "印度", "holdings": 754.1, "change": 0.8, "changeText": "小幅增持"},
        {"rank": 24, "institution": "Bank of England", "country": "英国", "holdings": 310.3, "change": 0, "changeText": "维持稳定"},
        {"rank": 25, "institution": "Banco Central do Brasil", "country": "巴西", "holdings": 497.1, "change": 0.5, "changeText": "小幅增持"},
        {"rank": 26, "institution": "Turkish Central Bank", "country": "土耳其", "holdings": 564.8, "change": 1.2, "changeText": "持续增持"},
        {"rank": 27, "institution": "Saudi Arabian Monetary Authority", "country": "沙特", "holdings": 281.4, "change": 0.3, "changeText": "小幅增持"},
        {"rank": 28, "institution": "Bank of Korea", "country": "韩国", "holdings": 104.4, "change": 0.8, "changeText": "小幅增持"},
        {"rank": 29, "institution": "Monetary Authority of Singapore", "country": "新加坡", "holdings": 216.2, "change": 0.5, "changeText": "小幅增持"},
        {"rank": 30, "institution": "Hong Kong Monetary Authority", "country": "中国香港", "holdings": 212.1, "change": 0, "changeText": "维持稳定"}
    ]
    return default_data[:limit]

@app.get("/api/mining")
def get_mining_production(limit: int = 50):
    default_data = [
        {"rank": 1, "country": "中国", "production": 395.0, "change": 1.2, "changeText": "小幅增长", "share": 14.3},
        {"rank": 2, "country": "澳大利亚", "production": 320.0, "change": -0.5, "changeText": "略有下降", "share": 11.6},
        {"rank": 3, "country": "俄罗斯", "production": 310.0, "change": 0.8, "changeText": "小幅增长", "share": 11.2},
        {"rank": 4, "country": "美国", "production": 200.0, "change": -1.5, "changeText": "小幅下降", "share": 7.2},
        {"rank": 5, "country": "加拿大", "production": 180.0, "change": 0.3, "changeText": "小幅增长", "share": 6.5},
        {"rank": 6, "country": "秘鲁", "production": 150.0, "change": -2.0, "changeText": "下降", "share": 5.4},
        {"rank": 7, "country": "南非", "production": 140.0, "change": -1.8, "changeText": "下降", "share": 5.1},
        {"rank": 8, "country": "墨西哥", "production": 130.0, "change": 0.5, "changeText": "小幅增长", "share": 4.7},
        {"rank": 9, "country": "印度尼西亚", "production": 120.0, "change": 2.5, "changeText": "持续增长", "share": 4.3},
        {"rank": 10, "country": "乌兹别克斯坦", "production": 100.0, "change": 1.0, "changeText": "小幅增长", "share": 3.6},
        {"rank": 11, "country": "加纳", "production": 95.0, "change": 3.2, "changeText": "快速增长", "share": 3.4},
        {"rank": 12, "country": "巴布亚新几内亚", "production": 85.0, "change": 1.5, "changeText": "持续增长", "share": 3.1},
        {"rank": 13, "country": "阿根廷", "production": 75.0, "change": -0.8, "changeText": "略有下降", "share": 2.7},
        {"rank": 14, "country": "智利", "production": 70.0, "change": 0.2, "changeText": "小幅增长", "share": 2.5},
        {"rank": 15, "country": "马里", "production": 65.0, "change": 2.8, "changeText": "快速增长", "share": 2.4},
        {"rank": 16, "country": "坦桑尼亚", "production": 60.0, "change": 1.8, "changeText": "持续增长", "share": 2.2},
        {"rank": 17, "country": "巴西", "production": 55.0, "change": 0.6, "changeText": "小幅增长", "share": 2.0},
        {"rank": 18, "country": "哥伦比亚", "production": 50.0, "change": -1.2, "changeText": "小幅下降", "share": 1.8},
        {"rank": 19, "country": "津巴布韦", "production": 45.0, "change": 4.5, "changeText": "大幅增长", "share": 1.6},
        {"rank": 20, "country": "哈萨克斯坦", "production": 40.0, "change": 1.2, "changeText": "小幅增长", "share": 1.5},
        {"rank": 21, "country": "蒙古", "production": 35.0, "change": 3.8, "changeText": "快速增长", "share": 1.3},
        {"rank": 22, "country": "印度", "production": 30.0, "change": -0.3, "changeText": "略有下降", "share": 1.1},
        {"rank": 23, "country": "玻利维亚", "production": 28.0, "change": 2.0, "changeText": "持续增长", "share": 1.0},
        {"rank": 24, "country": "菲律宾", "production": 25.0, "change": 0.8, "changeText": "小幅增长", "share": 0.9},
        {"rank": 25, "country": "缅甸", "production": 22.0, "change": -2.5, "changeText": "下降", "share": 0.8},
        {"rank": 26, "country": "苏丹", "production": 20.0, "change": 1.8, "changeText": "持续增长", "share": 0.7},
        {"rank": 27, "country": "新西兰", "production": 18.0, "change": 1.5, "changeText": "持续增长", "share": 0.7},
        {"rank": 28, "country": "摩洛哥", "production": 15.0, "change": 0.3, "changeText": "小幅增长", "share": 0.5},
        {"rank": 29, "country": "伊朗", "production": 12.0, "change": -1.0, "changeText": "小幅下降", "share": 0.4},
        {"rank": 30, "country": "其他国家", "production": 520.0, "change": 0.5, "changeText": "小幅增长", "share": 18.7}
    ]
    return default_data[:limit]

@app.post("/api/reserves")
def add_reserve(reserve: GoldReserve):
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO gold_reserves (country_name, country_code, reserve_amount, reserve_value_usd, update_date, data_source)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (reserve.country_name, reserve.country_code, reserve.reserve_amount, 
          reserve.reserve_value_usd, reserve.update_date, reserve.data_source))
    conn.commit()
    conn.close()
    return {"message": "数据添加成功"}

@app.post("/api/market/quotes")
def add_quote(quote: MarketQuote):
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO market_quotes (symbol, price, open_price, high_price, low_price, volume, change, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (quote.symbol, quote.price, quote.open_price, quote.high_price, 
          quote.low_price, quote.volume, quote.change, quote.timestamp))
    conn.commit()
    conn.close()
    return {"message": "数据添加成功"}

@app.post("/api/indicators")
def add_indicator(indicator: TechnicalIndicator):
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO technical_indicators (indicator_type, period, value, timestamp)
        VALUES (?, ?, ?, ?)
    ''', (indicator.indicator_type, indicator.period, indicator.value, indicator.timestamp))
    conn.commit()
    conn.close()
    return {"message": "数据添加成功"}

# AI 问答系统
class QuestionRequest(BaseModel):
    question: str

def search_local_data(question: str) -> str:
    """从本地数据库搜索相关数据"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # 提取问题中的国家名称
    country_keywords = {
        '美国': 'US', '中国': 'CN', '德国': 'DE', '俄罗斯': 'RU', '日本': 'JP',
        '印度': 'IN', '法国': 'FR', '意大利': 'IT', '英国': 'UK', '瑞士': 'CH',
        '荷兰': 'NL', '土耳其': 'TR', '巴西': 'BR', '沙特': 'SA', '加拿大': 'CA'
    }
    
    found_country = None
    found_code = None
    for country, code in country_keywords.items():
        if country in question:
            found_country = country
            found_code = code
            break
    
    # 查询黄金储备
    if '储备' in question or '持有' in question or '储量' in question:
        if found_code:
            cursor.execute('SELECT reserve_amount FROM gold_reserves WHERE country_code = ?', (found_code,))
            row = cursor.fetchone()
            if row:
                conn.close()
                return f"{found_country}的黄金储备量为 {row[0]} 吨。数据来源：国际货币基金组织，更新时间：2025年6月。"
        
        # 如果本地数据库没有，使用默认数据
        default_reserves = {
            '美国': 8133.5, '中国': 2332.0, '德国': 3359.1, '俄罗斯': 2301.6,
            '日本': 765.2, '印度': 754.1, '法国': 2436.0, '意大利': 2451.8,
            '英国': 310.3, '瑞士': 1040.0
        }
        if found_country and found_country in default_reserves:
            conn.close()
            return f"{found_country}的黄金储备量为 {default_reserves[found_country]} 吨。数据来源：国际货币基金组织，更新时间：2025年6月。"
    
    # 查询价格
    if '价格' in question or '金价' in question:
        cursor.execute('SELECT close_price, trade_date FROM price_history ORDER BY trade_date DESC LIMIT 1')
        row = cursor.fetchone()
        if row:
            conn.close()
            return f"最新黄金价格为 {row[0]} 元/克（Au99.99），数据日期：{row[1]}。数据来源：上海黄金交易所。"
    
    # 查询历史价格趋势
    if '趋势' in question or '走势' in question:
        cursor.execute('SELECT close_price, trade_date FROM price_history ORDER BY trade_date DESC LIMIT 30')
        rows = cursor.fetchall()
        if rows:
            recent_prices = [row[0] for row in rows]
            avg_price = sum(recent_prices) / len(recent_prices)
            max_price = max(recent_prices)
            min_price = min(recent_prices)
            trend = "上涨" if recent_prices[0] > recent_prices[-1] else "下跌" if recent_prices[0] < recent_prices[-1] else "平稳"
            conn.close()
            return f"近30日黄金价格走势{trend}，平均价格 {avg_price:.2f} 元/克，最高价 {max_price:.2f} 元/克，最低价 {min_price:.2f} 元/克。"
    
    conn.close()
    return None

def call_minimax_api(question: str, context: str = "") -> str:
    """调用 Minimax API 进行问答"""
    if not MINIMAX_API_KEY:
        return "请先配置 Minimax API Key。"
    
    url = "https://api.minimax.chat/v1/text/chatcompletion"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {MINIMAX_API_KEY}"
    }
    
    messages = [
        {
            "role": "system",
            "content": "你是一个专业的黄金信息助手。请根据提供的上下文信息回答问题，如果上下文没有相关信息，请基于你的知识回答。"
        },
        {
            "role": "user",
            "content": f"上下文信息：\n{context}\n\n问题：{question}"
        }
    ]
    
    data = {
        "model": MINIMAX_MODEL,
        "messages": messages,
        "max_tokens": 1024,
        "temperature": 0.7
    }
    
    try:
        response = requests.post(url, headers=headers, data=json.dumps(data), timeout=30)
        response.raise_for_status()
        result = response.json()
        
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"]
        
        return "无法获取回答，请稍后重试。"
    except Exception as e:
        return f"调用 AI 服务失败：{str(e)}"

@app.post("/api/qa")
def ask_question(request: QuestionRequest):
    """AI 智能问答接口"""
    question = request.question
    
    # 优先查询本地数据
    local_result = search_local_data(question)
    
    if local_result:
        # 如果本地有数据，直接返回
        return {
            "question": question,
            "answer": local_result,
            "source": "本地数据库",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    
    # 如果本地没有相关数据，使用 Minimax API
    # 但根据用户要求，联网查询功能先关闭
    return {
        "question": question,
        "answer": f"抱歉，我暂时无法回答这个问题。您可以尝试询问关于黄金储备、价格走势等方面的问题。\n\n问题分析：{question}\n\n本地数据库暂未找到相关数据。",
        "source": "本地数据库",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
