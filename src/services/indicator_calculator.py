import numpy as np
import sqlite3
from datetime import datetime

DATABASE = "f:/goldmanger/src/data/gold_data.db"

def calculate_ma(prices, period=20):
    """计算移动平均线"""
    if len(prices) < period:
        return None
    
    prices = np.array(prices, dtype=float)
    weights = np.ones(period) / period
    ma = np.convolve(prices, weights, mode='valid')
    return ma[-1] if len(ma) > 0 else None

def calculate_macd(prices, fast_period=12, slow_period=26, signal_period=9):
    """计算MACD指标"""
    if len(prices) < slow_period:
        return None, None, None
    
    prices = np.array(prices, dtype=float)
    
    ema_fast = calculate_ema(prices, fast_period)
    ema_slow = calculate_ema(prices, slow_period)
    
    dif = ema_fast - ema_slow
    dea = calculate_ema(dif, signal_period)
    histogram = dif - dea
    
    return dif[-1] if len(dif) > 0 else None, dea[-1] if len(dea) > 0 else None, histogram[-1] if len(histogram) > 0 else None

def calculate_ema(prices, period):
    """计算指数移动平均线"""
    if len(prices) < period:
        return np.array([])
    
    prices = np.array(prices, dtype=float)
    alpha = 2 / (period + 1)
    ema = np.zeros(len(prices))
    ema[period - 1] = np.mean(prices[:period])
    
    for i in range(period, len(prices)):
        ema[i] = alpha * prices[i] + (1 - alpha) * ema[i - 1]
    
    return ema[period - 1:]

def calculate_rsi(prices, period=14):
    """计算相对强弱指标"""
    if len(prices) < period + 1:
        return None
    
    prices = np.array(prices, dtype=float)
    deltas = np.diff(prices)
    
    gains = deltas.copy()
    gains[gains < 0] = 0
    
    losses = -deltas.copy()
    losses[losses < 0] = 0
    
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    
    if avg_loss == 0:
        return 100.0
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    
    for i in range(period, len(deltas)):
        avg_gain = ((avg_gain * (period - 1)) + gains[i]) / period
        avg_loss = ((avg_loss * (period - 1)) + losses[i]) / period
        
        if avg_loss == 0:
            rsi = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
    
    return round(rsi, 2)

def calculate_bollinger_bands(prices, period=20):
    """计算布林带"""
    if len(prices) < period:
        return None, None, None
    
    prices = np.array(prices, dtype=float)
    ma = calculate_ma(prices, period)
    std = np.std(prices[-period:])
    
    upper_band = ma + 2 * std
    lower_band = ma - 2 * std
    
    return upper_band, ma, lower_band

def get_historical_prices(count=60):
    """获取历史价格数据"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('SELECT price FROM market_quotes ORDER BY timestamp DESC LIMIT ?', (count,))
    rows = cursor.fetchall()
    conn.close()
    
    prices = [row[0] for row in rows]
    prices.reverse()
    
    if not prices:
        prices = [420 + i * 0.5 for i in range(count)]
    
    return prices

def calculate_all_indicators():
    """计算所有技术指标"""
    prices = get_historical_prices(60)
    
    indicators = {}
    
    ma_20 = calculate_ma(prices, 20)
    ma_50 = calculate_ma(prices, 50)
    indicators["MA"] = [
        {"period": 20, "value": round(ma_20, 2) if ma_20 else None},
        {"period": 50, "value": round(ma_50, 2) if ma_50 else None}
    ]
    
    dif, dea, histogram = calculate_macd(prices)
    indicators["MACD"] = {
        "DIF": round(dif, 2) if dif else None,
        "DEA": round(dea, 2) if dea else None,
        "Histogram": round(histogram, 2) if histogram else None
    }
    
    rsi = calculate_rsi(prices, 14)
    indicators["RSI"] = {"period": 14, "value": rsi}
    
    upper, middle, lower = calculate_bollinger_bands(prices, 20)
    indicators["BOLLINGER"] = {
        "upper": round(upper, 2) if upper else None,
        "middle": round(middle, 2) if middle else None,
        "lower": round(lower, 2) if lower else None
    }
    
    return indicators

def save_indicators(indicators):
    """保存技术指标到数据库"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    for ma in indicators.get("MA", []):
        if ma["value"] is not None:
            cursor.execute('''
                INSERT INTO technical_indicators (indicator_type, period, value, timestamp)
                VALUES (?, ?, ?, ?)
            ''', ("MA", ma["period"], ma["value"], timestamp))
    
    macd = indicators.get("MACD", {})
    if macd.get("DIF") is not None:
        cursor.execute('''
            INSERT INTO technical_indicators (indicator_type, period, value, timestamp)
            VALUES (?, ?, ?, ?)
        ''', ("MACD_DIF", None, macd["DIF"], timestamp))
    
    if macd.get("DEA") is not None:
        cursor.execute('''
            INSERT INTO technical_indicators (indicator_type, period, value, timestamp)
            VALUES (?, ?, ?, ?)
        ''', ("MACD_DEA", None, macd["DEA"], timestamp))
    
    rsi = indicators.get("RSI", {})
    if rsi.get("value") is not None:
        cursor.execute('''
            INSERT INTO technical_indicators (indicator_type, period, value, timestamp)
            VALUES (?, ?, ?, ?)
        ''', ("RSI", rsi["period"], rsi["value"], timestamp))
    
    conn.commit()
    conn.close()

def run_indicator_calculation():
    """执行指标计算任务"""
    print("开始计算技术指标...")
    
    indicators = calculate_all_indicators()
    save_indicators(indicators)
    
    print("技术指标计算完成:")
    print(f"MA(20): {indicators['MA'][0]['value']}")
    print(f"MA(50): {indicators['MA'][1]['value']}")
    print(f"MACD DIF: {indicators['MACD']['DIF']}")
    print(f"MACD DEA: {indicators['MACD']['DEA']}")
    print(f"RSI(14): {indicators['RSI']['value']}")
    
    return indicators

if __name__ == "__main__":
    run_indicator_calculation()
