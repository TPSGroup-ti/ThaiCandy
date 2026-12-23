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
