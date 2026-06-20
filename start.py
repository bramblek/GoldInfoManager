import subprocess
import sys
import time

def start_backend():
    """启动后端API服务"""
    print("启动后端API服务...")
    backend_proc = subprocess.Popen([
        sys.executable, "-m", "uvicorn", 
        "src.api.main:app", 
        "--host", "0.0.0.0", 
        "--port", "8000",
        "--reload"
    ], cwd="f:/goldmanger")
    return backend_proc

def start_frontend():
    """启动前端HTTP服务器"""
    # 不再需要单独的前端服务器，由FastAPI提供静态文件
    return None

def run_data_collection():
    """执行数据采集"""
    print("执行数据采集...")
    subprocess.run([sys.executable, "-c", "from src.services.collector import run_collection; run_collection()"], 
                   cwd="f:/goldmanger", capture_output=True)

def run_indicator_calculation():
    """执行指标计算"""
    print("执行指标计算...")
    subprocess.run([sys.executable, "-c", "from src.services.indicator_calculator import run_indicator_calculation; run_indicator_calculation()"], 
                   cwd="f:/goldmanger", capture_output=True)

if __name__ == "__main__":
    print("=" * 50)
    print("黄金信息收集系统启动器")
    print("=" * 50)
    
    run_data_collection()
    run_indicator_calculation()
    
    backend_proc = start_backend()
    
    print("\n服务已启动:")
    print("  - 访问地址: http://localhost:8000")
    print("\n按 Ctrl+C 停止服务")
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n正在停止服务...")
        backend_proc.terminate()
        backend_proc.wait()
        print("服务已停止")
