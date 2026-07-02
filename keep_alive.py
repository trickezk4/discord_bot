from flask import Flask
from threading import Thread

# Khởi tạo một ứng dụng Flask nhỏ
app = Flask("")

# Tạo một route (đường dẫn) mặc định. 
# Khi có ai đó (hoặc dịch vụ ping) truy cập vào URL của Render, nó sẽ trả về dòng chữ này.
@app.route('/')
def home():
    return "Bot đang sống nhăn răng! Đừng lo!"

# Hàm này sẽ chạy server Flask trên port 8080
def run():
    # host="0.0.0.0" để Render có thể truy cập từ bên ngoài vào web server này
    app.run(host="0.0.0.0", port=8080)

# Hàm này dùng để gọi web server chạy trên một luồng (thread) riêng biệt
# Nhờ vậy nó không làm kẹt luồng chính của bot Discord
def keep_alive():
    t = Thread(target=run)
    t.start()