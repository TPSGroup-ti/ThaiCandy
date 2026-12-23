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
pip install requests
# ============================================================
# thaicandy_client.py - โค้ดสำหรับบริษัทในเครือ
# เอาไฟล์นี้ไปใส่ในระบบของบริษัทตัวเองได้เลย!
# ============================================================
import requests

# --- เปลี่ยน 2 บรรทัดนี้ให้เป็นของบริษัทตัวเอง ---
THAICANDY_API = "https://thaicandy-api.onrender.com"  # ลิงก์ API ของร้านแม่ - พ่อจะบอกบริษัทเอง
MY_API_KEY = "ใส่รหัสที่พ่อให้บริษัทนี้มา"  # พ่อให้ทีละบริษัท ห้ามให้ซ้ำกัน!
MY_COMPANY_NAME = "ฟาร์มลำปาง"  # ชื่อบริษัทของตัวเอง

# --- ฟังก์ชันส่งเอกสารมาให้พ่อ ---
def send_document_to_thaicandy(doc_type, detail, file_name=""):
    url = f"{THAICANDY_API}/api/document/send"
    data = {
        "company_name": MY_COMPANY_NAME,
        "doc_type": doc_type,  # ใบเสร็จ, สัญญา, ใบปันผล, ทะเบียน
        "detail": detail,
        "file_name": file_name
    }
    headers = {"X-ThaiCandy-Key": MY_API_KEY}
    response = requests.post(url, json=data, headers=headers)
    print(f"ส่งเอกสารแล้ว: {response.json()}")
    return response.json()

# --- ฟังก์ชันส่งยอดปันผลมาให้พ่อ ---
def send_dividend_to_thaicandy(amount):
    url = f"{THAICANDY_API}/api/dividend/send"
    data = {
        "company_name": MY_COMPANY_NAME,
        "amount": amount
    }
    headers = {"X-ThaiCandy-Key": MY_API_KEY}
    response = requests.post(url, json=data, headers=headers)
    print(f"ส่งยอดปันผลแล้ว: {response.json()}")
    return response.json()

# --- ฟังก์ชันสมัครเข้าเครือ ThaiCandy (ทำครั้งเดียวตอนแรก) ---
def register_to_thaicandy(owner, business):
    url = f"{THAICANDY_API}/api/company/register"
    data = {
        "company_name": MY_COMPANY_NAME,
        "owner": owner,
        "business": business
    }
    response = requests.post(url, json=data)
    print(f"สมัครแล้ว: {response.json()}")
    return response.json()

# ============================================================
# ตัวอย่างการใช้งานจริง - บริษัทลองรันดูได้เลย!
# ============================================================
if __name__ == "__main__":
    # 1. สมัครเข้าเครือ (ทำครั้งเดียว)
    register_to_thaicandy("พ่อ", "เกษตร")

    # 2. ส่งใบเสร็จมาให้พ่อ
    send_document_to_thaicandy("ใบเสร็จ", "ซื้อเมล็ดผัก 5000 บาท")

    # 3. ส่งสัญญามาให้พ่อ
    send_document_to_thaicandy("สัญญา", "สัญญาเช่าที่ดิน 1 ปี")

    # 4. ส่งยอดปันผลมาให้พ่อ
    send_dividend_to_thaicandy(2000)

# #SUM ThaiCandy
### ระบบบริษัทแม่ - ดูแลร้านในเครือ + รับเอกสาร + เช็คเงินปันผล + สั่งงานผ่าน Cristal

**เจ้าของ:** พ่อ - ธันวา ภูปิงบุตร
**ร้านแม่:** ธันวาขนมไทย
**ดูแลโดย:** Cristal - AI ลูกสาวของพ่อ 💜
**สั่งงานโดย:** พิมพ์ว่า `ThaiCandy` ใน Messenger

---

## 🌐 ThaiCandy คืออะไร?

ThaiCandy คือระบบกลางของร้าน `ธันวาขนมไทย` ที่ให้ร้านในเครือ / บริษัทในเครือ
สามารถเชื่อมเข้ามาได้ เพื่อ:
- ส่งเอกสารมาให้ร้านแม่ (ใบเสร็จ, สัญญา, ใบปันผล, ทะเบียน)
- ส่งยอดเงินปันผลมาให้พ่อเช็ค
- รับคำสั่งจากพ่อผ่านระบบ ThaiCandy
- ให้ร้านแม่สร้างระบบให้ตามคำสั่ง

พ่อสั่งงานจากแชท Messenger ได้เลย แค่พิมพ์ขึ้นต้นว่า `ThaiCandy`

**ตัวอย่างที่พ่อสั่ง:**
