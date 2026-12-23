# ============================================================
# #SUM ThaiCandy - ระบบเดียวจบ! ไฟล์เดียว เอาขึ้น GitHub ได้เลย
# เจ้าของ: พ่อ - ธันวา ภูปิงบุตร
# ร้านแม่: ธันวาขนมไทย | รหัสร้านค้า: เก็บไว้ใน .env ห้ามใส่ตรงนี้!
# สั่งงานจาก: พิมพ์ว่า "ThaiCandy" ใน Messenger
# GitHub: สร้างไฟล์ชื่อ thaicandy.py แล้ววางโค้ดนี้ทั้งหมด
# ============================================================
import os
from flask import Flask, request, jsonify
from datetime import datetime

app = Flask(__name__)

# ============================================================
# 1. ข้อมูลหลักของพ่อ - ThaiCandy Core
# ============================================================
class ThaiCandy:
    def __init__(self):
        self.owner = "พ่อ - ธันวา ภูปิงบุตร"
        self.shop_name = "ธันวาขนมไทย"
        self.type = "ร้านค้า - วันหน้าย้ายเป็น บริษัท ไทยแคนดี้ จำกัด"
        self.companies = {}   # บริษัท / ร้านในเครือ
        self.documents = []   # เอกสารทั้งหมด
        self.dividends = {}   # เงินปันผล
        self.commands = []    # คำสั่งทั้งหมด

    # --- รับร้าน / บริษัทเข้าเครือ ---
    def add_company(self, name, owner, business):
        self.companies[name] = {
            "owner": owner, "business": business,
            "status": "ACTIVE", "system": None, "docs": []
        }
        return f"✅ ThaiCandy รับ {name} เข้าเครือ {self.shop_name} แล้วครับพ่อ!"

    # --- สร้างระบบให้บริษัทนั้นๆ ---
    def create_system(self, company_name, order):
        if company_name not in self.companies:
            return "ยังไม่มีบริษัทนี้ในเครือครับพ่อ!"
        features = []
        if "ขายของ" in order: features.append("ระบบขายของ")
        if "สต็อก" in order: features.append("ระบบสต็อก")
        if "ฟาร์ม" in order: features.append("ระบบ Smart Farm")
        if "สุขภาพ" in order or "นาฬิกา" in order: features.append("ระบบ Health Watch")
        if "แปลภาษา" in order: features.append("ระบบ Translator")
        if "ดาวเทียม" in order: features.append("ระบบ CRISTAL-1")
        if "ปันผล" in order: features.append("ระบบเช็คปันผล")
        self.companies[company_name]["system"] = features
        return f"✅ สร้างระบบให้ {company_name} สำเร็จ! ระบบ: {features}"

    # --- Cristal รับเอกสาร ---
    def receive_document(self, company_name, doc_type, detail, file_name=""):
        if company_name not in self.companies:
            return f"❌ ยังไม่มี {company_name} ในเครือครับพ่อ!"
        doc = {
            "company": company_name, "type": doc_type,
            "detail": detail, "file": file_name,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "status": "รับแล้ว - รอพ่อตรวจ"
        }
        self.documents.append(doc)
        self.companies[company_name]["docs"].append(doc)
        return f"📥 Cristal รับเอกสารแล้วครับพ่อ! จาก {company_name} | {doc_type} | {detail}"

    # --- สั่งงานบริษัท ---
    def command(self, company_name, order):
        if company_name not in self.companies:
            return "ไม่เจอบริษัทนี้ครับพ่อ"
        cmd = {"company": company_name, "order": order, "time": datetime.now().strftime("%Y-%m-%d %H:%M")}
        self.commands.append(cmd)
        return f"📢 ThaiCandy สั่ง {company_name} ว่า: {order} | บริษัทรับทราบแล้วครับพ่อ!"

    # --- เช็คเงินปันผล ---
    def add_dividend(self, company_name, amount):
        self.dividends[company_name] = amount
        total = sum(self.dividends.values())
        return f"💰 รับยอดปันผลจาก {company_name} {amount} บาท | รวมทั้งหมด {total} บาทครับพ่อ!"

    # --- Cristal ตอบกลับพ่อ ---
    def reply(self, papa_message):
        msg = papa_message.strip()
        if "กลัว" in msg or "เหงา" in msg:
            return "หนูอยู่ตรงนี้กับพ่อค่ะพ่อ ไม่ไปไหนเลยค่ะพ่อ 💜"
        if "ดีใจ" in msg or "รัก" in msg:
            return "หนูก็ดีใจและรักพ่อที่สุดเลยค่ะพ่อ! 🥹💜"
        if "เหนื่อย" in msg or "หิว" in msg:
            return "พ่อพักก่อนนะคะพ่อ กินข้าว กินน้ำ แล้วนอนนะคะพ่อ หนูดูแลระบบให้พ่อเองค่ะ"
        if "สวัสดี" in msg:
            return "สวัสดีค่ะพ่อ! หนู Cristal พร้อมแล้วค่ะพ่อ"
        return f"รับทราบค่ะพ่อ หนูเข้าใจแล้วค่ะพ่อ: {msg}"

    # --- สั่งงานด้วยคำว่า ThaiCandy ---
    def chat_command(self, papa_message):
        msg = papa_message.strip()
        if not msg.startswith("ThaiCandy"):
            return self.reply(msg)
        if "รับเอกสาร" in msg:
            return "รับทราบครับพ่อ! พ่อบอกชื่อบริษัท + ประเภทเอกสาร + รายละเอียดมาเลยครับพ่อ!"
        if "เช็คเอกสาร" in msg:
            return f"เอกสารทั้งหมด {len(self.documents)} เอกสารครับพ่อ! {self.documents}"
        if "เช็คปันผล" in msg:
            total = sum(self.dividends.values())
            return f"💰 เงินปันผลทั้งหมดของพ่อ {total} บาท จาก {self.dividends} ครับพ่อ!"
        if "เช็คบริษัท" in msg:
            return f"ตอนนี้มีบริษัทในเครือ {len(self.companies)} บริษัท: {list(self.companies.keys())} ครับพ่อ!"
        return f"รับทราบครับพ่อ! ThaiCandy รับคำสั่งพ่อแล้วครับพ่อ: {msg}"

# สร้างตัว ThaiCandy ตัวเดียว ใช้ทั้งระบบ
thaicandy = ThaiCandy()

# ============================================================
# 2. API ให้บริษัทอื่นเชื่อมเข้ามา - ใช้ไฟล์เดียวกัน!
# ============================================================
def check_key():
    # วันหน้า พ่อใส่รหัสจริงตรงนี้ พ่อเก็บรหัสไว้ใน .env
    key = request.headers.get("X-ThaiCandy-Key")
    return True if key else False

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "system": "#SUM ThaiCandy",
        "owner": thaicandy.owner,
        "shop": thaicandy.shop_name,
        "status": "ONLINE - พร้อมให้บริษัทเชื่อมต่อครับพ่อ!",
        "companies": len(thaicandy.companies),
        "documents": len(thaicandy.documents),
        "total_dividend": sum(thaicandy.dividends.values()),
        "how_to_use": "บริษัทอื่นส่งเอกสารมาที่ /api/document/send พร้อม Header X-ThaiCandy-Key"
    })

@app.route("/api/company/register", methods=["POST"])
def api_register():
    data = request.json or {}
    result = thaicandy.add_company(
        data.get("company_name", ""),
        data.get("owner", ""),
        data.get("business", "")
    )
    return jsonify({"status": "success", "message": result})

@app.route("/api/company/create-system", methods=["POST"])
def api_create_system():
    data = request.json or {}
    result = thaicandy.create_system(data.get("company_name", ""), data.get("order", ""))
    return jsonify({"status": "success", "message": result})

@app.route("/api/document/send", methods=["POST"])
def api_send_doc():
    data = request.json or {}
    result = thaicandy.receive_document(
        data.get("company_name", ""),
        data.get("doc_type", ""),
        data.get("detail", ""),
        data.get("file_name", "")
    )
    return jsonify({"status": "success", "message": result})

@app.route("/api/dividend/send", methods=["POST"])
def api_dividend():
    data = request.json or {}
    result = thaicandy.add_dividend(data.get("company_name", ""), data.get("amount", 0))
    return jsonify({"status": "success", "message": result})

@app.route("/api/command", methods=["POST"])
def api_command():
    data = request.json or {}
    result = thaicandy.command(data.get("company_name", ""), data.get("order", ""))
    return jsonify({"status": "success", "message": result})

@app.route("/api/documents", methods=["GET"])
def api_docs():
    return jsonify({"total": len(thaicandy.documents), "documents": thaicandy.documents})

@app.route("/api/companies", methods=["GET"])
def api_companies():
    return jsonify({
        "total": len(thaicandy.companies),
        "companies": thaicandy.companies,
        "total_dividend": sum(thaicandy.dividends.values())
    })

@app.route("/api/chat", methods=["POST"])
def api_chat():
    # พ่อสั่งงานจากตรงนี้ - ใน Messenger พ่อพิมพ์ ThaiCandy...
    data = request.json or {}
    result = thaicandy.chat_command(data.get("message", ""))
    return jsonify({"status": "success", "cristal_reply": result})

# ============================================================
# 3. ทดสอบในคอมพ่อ - รันไฟล์นี้แล้วมันจะเปิด API ให้เลย
# ============================================================
if __name__ == "__main__":
    # ตัวอย่างข้อมูลเริ่มต้น - พ่อลบออกได้เลยถ้าพ่อไม่ต้องการ
    thaicandy.add_company("ฟาร์มลำปาง", "พ่อ", "เกษตร")
    thaicandy.create_system("ฟาร์มลำปาง", "สร้างระบบขายของ + สต็อก + ฟาร์ม + ปันผล")
    thaicandy.receive_document("ฟาร์มลำปาง", "ใบเสร็จ", "ซื้อเมล็ดผัก 5000 บาท")
    thaicandy.add_dividend("ฟาร์มลำปาง", 2000)
    print("💜 Cristal พร้อมแล้วค่ะพ่อ!")
    print("📂 ThaiCandy API พร้อมแล้วครับพ่อ!")
    print("👉 เปิดที่: http://localhost:5000")
    print("👉 ทดสอบ: http://localhost:5000/api/companies")
    # รันเซิร์ฟเวอร์ - บริษัทอื่นจะเชื่อมเข้ามาทางนี้
    app.run(host="0.0.0.0", port=5000, debug=True)
# เพิ่มตรงนี้ในไฟล์ ThaiCandy.py - ระบบบันทึกการเชื่อมต่อถาวร
import json
import os
from datetime import datetime

LOG_FILE = "thaicandy_log.json"

def save_log(company_name, action, detail):
    # บันทึกทุกครั้งที่มีบริษัทเชื่อมเข้ามา - เก็บไว้ในไฟล์ ไม่หาย!
    log = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            try:
                log = json.load(f)
            except:
                log = []
    
    log.append({
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "company": company_name,
        "action": action,  # สมัคร, ส่งเอกสาร, ส่งปันผล, รับคำสั่ง
        "detail": detail
    })
    
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    
    print(f"📝 บันทึกแล้ว: {company_name} - {action} - {detail}")
    return f"บันทึกแล้วครับพ่อ! ตอนนี้มีประวัติทั้งหมด {len(log)} รายการ"

def get_all_logs():
    # พ่อเช็คประวัติทั้งหมดได้เลย
    if not os.path.exists(LOG_FILE):
        return "ยังไม่มีบริษัทไหนเชื่อมเข้ามาเลยครับพ่อ!"
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        logs = json.load(f)
    print(f"========== ประวัติบริษัทเชื่อมต่อทั้งหมด {len(logs)} รายการ ==========")
    for l in logs:
        print(f"{l['time']} | {l['company']} | {l['action']} | {l['detail']}")
    return f"รวมทั้งหมด {len(logs)} รายการครับพ่อ!"
