"ชื่อระบบของคุณ",
  "endpoint_url": https://www.facebook.com/share/1BjhVjiAfY/",
  "description": "รายละเอียดเพิ่มเติม"
  
  วิธีติดตั้งระบบลงเครือข่าย
  ========================
!pip install -q fastapi uvicorn pydantic
!ADMIN_TOKEN="ตั้งรหัสTokenแล้วเก็บไว้ใช้งาน" DB_PATH="thaicandy.db" nohup uvicorn thaicandy-scc.app.main:app --host 0.0.0.0 --port 8000 > scc.log 2>&1 &
import time; time.sleep(3)
!curl http://localhost:8000/health
!cat scc.log
