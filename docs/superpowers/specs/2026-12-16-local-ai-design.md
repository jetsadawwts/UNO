# Design: Local AI — ใช้ AI ในเครื่อง (Ollama) ร่วมกับ Claude ใน `uno` ปกติ (v0.5.55)

วันที่: 2026-12-16 · ต่อจาก: `2026-12-11-team-models-design.md` (v0.5.53) · สถานะ: อนุมัติแล้ว 2026-12-16; แก้ 2026-12-17 (ชื่อรวมเป็น Local AI, ชื่อเล่นต่อโมเดล)

## ทำไม
- เจ้าของอยากให้สมาชิกบางคนในทีม AI ทำงานบนโมเดลในเครื่อง (Ollama) เพื่อประหยัดโควต้า Claude และลองโมเดลอื่น เช่น DeepSeek, Qwen
- ส่วนงานที่ต้องคิดหนัก (Uno ตัวหลัก, การวางแผน, การรีวิว) ยังใช้ Claude
- ปัญหาของ `uno-local` เดิม:
  - ทั้ง session ต้องใช้โมเดลเดียว
  - ต้องมีคำสั่งแยก และประวัติแยก
  - qwen4 ที่เปิดโหมดคิดมักคิดยาวจนชนเพดาน output 32768 token (`exceeded the 32768 output token maximum`)

## เป้าหมาย
- ใช้คำสั่ง `uno` คำสั่งเดียว
- ในหน้าตั้งค่า **ทีม AI** เลือกได้ต่อสมาชิกว่าจะใช้ **<ชื่อ> (<โมเดล Ollama>)** และแต่ละคนใช้คนละโมเดลได้
- ถ้า Local AI ใช้ไม่ได้ `uno` ต้องยังทำงานได้ โดยสมาชิก Local AI ไปใช้รุ่นสำรอง (ค่าเริ่มต้น Sonnet)
- ไม่ชนเพดาน output อีก
- ลบ `uno-local` ออกจาก UNO ทั้งหมด

## ไม่ทำ
- ไม่ให้ Uno ตัวหลักใช้ Local AI
- ไม่สลับไปรุ่นสำรองเองระหว่าง session (ถ้า LiteLLM ล่มกลางทาง ให้เปิด `uno` ใหม่)
- UNO ไม่ติดตั้ง LiteLLM หรือ Ollama ให้ เจ้าของติดตั้งเอง และ UNO ให้ตัวอย่าง config

## สิ่งที่ห้ามเกิด
- ไม่ใช่สัญญาความเป็นส่วนตัว: hybrid ไม่ได้ทำให้โค้ดอยู่แค่ในเครื่อง เพราะ Uno ตัวหลักยังส่งโค้ดไป Anthropic คู่มือต้องเขียนไว้ชัด
- Ollama หรือ LiteLLM เปิดให้เข้าถึงจากอินเทอร์เน็ตแบบ HTTP ธรรมดา
- token การ login ของ Claude ถูกเก็บหรือ log ไว้ที่ LiteLLM
- สมาชิกที่ตั้งเป็น Local AI ถูกเรียกด้วย Claude แบบเงียบๆ โดยไม่มีบันทึก ทุกครั้งต้องเห็นใน dashboard ว่าใช้โมเดลไหนจริง

## ทางเลือกที่พิจารณา
1. **ยืมชื่อ `haiku` เป็นทางไป Ollama** (เสนอก่อน แล้วไม่เลือก)
   - ได้แค่โมเดลเดียว
   - ใช้ Claude Haiku ตัวจริงไม่ได้
   - งานเบื้องหลังของ Claude Code ที่ใช้ haiku จะไป Ollama ด้วย
2. **เขียนชื่อโมเดลเต็มลง `model:` ในไฟล์ agent ที่ติดตั้งแล้ว** (เลือก)
   - Claude Code ส่งชื่อนี้ไปตรงๆ และ LiteLLM แยกตามชื่อ
   - หลักฐานว่าใช้ได้: Mu (`model: qwen3.8:27b`) ทำงานได้จริงบน `uno-local`
   - ข้อเสีย: ไฟล์ของ plugin ถูกเขียนทับตอนอัปเดต แก้โดยให้ `uno` เขียนกลับทุกครั้งที่เปิด
3. **สร้าง agent ชุดใหม่ใน `~/.claude/agents/`** (ไม่เลือก)
   - ชื่อสมาชิกจะเปลี่ยน และ skill ทุกตัวที่เรียก `core:<id>` ต้องรู้จักชื่อใหม่

## ภาพรวม
```
uno ──เช็ก LiteLLM (≤2 วิ)──┬─ ทำงาน → ANTHROPIC_BASE_URL=LiteLLM
                            │           ไฟล์ agent: model: <โมเดล Local AI>
                            │           claude-*  → Anthropic (login ของเจ้าของ)
                            │           อื่นๆ      → Ollama (ปิดโหมดคิด)
                            └─ ไม่ทำงาน → Claude ตรง + แจ้งเตือน
                                        ไฟล์ agent: model: <รุ่นสำรอง>
```

## ส่วนประกอบ

### 1. LiteLLM (เจ้าของติดตั้ง, UNO ให้ตัวอย่าง)
- เพิ่มไฟล์ `docs/local-ai/litellm.example.yaml` ที่:
  - ส่ง `claude-*` ไป Anthropic โดยส่งต่อ token การ login ของ Claude Code ไม่เก็บ API key
  - ให้แต่ละโมเดล Ollama มีชื่อเล่นเป็น `model_name` ใน LiteLLM ชื่อนี้คือชื่อที่ UNO แสดงและบันทึก (ชื่อเก็บที่ config ของ LiteLLM ที่เดียว):

    | ชื่อ | โมเดล Ollama |
    |---|---|
    | Transcendence | `gemma4:26b` |
    | Genesis | `deepseek-r1:32b` |
    | Elysium | `qwen4:35b-a3b` |
    | Aether | `llama3.3:70b-instruct-q2_K` |

  - ใส่ `model_info.supports_function_calling` ของแต่ละโมเดลตามผลทดสอบงาน 0 (ตัวที่เรียกเครื่องมือไม่ได้ = `false`)
  - ปิดโหมดคิดทุกโมเดล Ollama
  - ตั้ง fallback ของแต่ละโมเดล Ollama → `claude-sonnet` (ใช้ตอน LiteLLM ทำงานแต่ Ollama ล่ม)
  - ฟังแค่ `127.0.0.1`
  - ปิดการ log header และเนื้อหาคำขอ
- Ollama ต้องเข้าถึงผ่าน VPN (Tailscale/WireGuard) หรือ HTTPS ที่มี token
- คู่มือต้องบอกให้ปิดพอร์ต HTTP ที่เปิดออกอินเทอร์เน็ตอยู่

### 2. คำสั่ง `uno` (shell function ในคู่มือ + `scripts/local_ai.py`)
- ถ้าไม่ได้ตั้ง `UNO_LOCAL_AI_URL` (เช่น `http://127.0.0.1:4000`) → เปิด `claude` เหมือนเดิม และทุกอย่างทำงานแบบปัจจุบัน
- ถ้าตั้งไว้ ให้รัน `python3 scripts/local_ai.py launch` ก่อนเปิด `claude` ซึ่งจะ:
  1. เช็ก `GET <url>/health/liveliness` (timeout 2 วิ)
  2. ถ้าทำงาน: อ่านโมเดลจาก `GET <url>/model/info` (ไม่รวมชื่อที่ขึ้นต้น `claude`): ชื่อเล่น (`model_name`), โมเดลจริง (`litellm_params.model` ตัด `ollama/` ออก) และ `model_info.supports_function_calling`
  3. เขียน `~/UNO/data/local-ai-state.json` = `{"version":1,"up":true|false,"checked":"<ISO>","models":[{"name":"Elysium","model":"qwen4:35b-a3b","tools":true}, ...]}` (atomic, 0600)
  4. เขียน `model:` ของไฟล์ agent ใน plugin ที่ติดตั้งอยู่ (path จาก `installed_plugins.json`) ตามตาราง:

     | สมาชิกตั้งเป็น | Local AI ทำงาน | Local AI ไม่ทำงาน |
     |---|---|---|
     | `local:<Name>` | `model: <Name>` | `model: <รุ่นสำรอง>` |
     | อย่างอื่น | คืนบรรทัด `model:` เดิมของไฟล์นั้น (หรือไม่มีบรรทัด) | เหมือนกัน |

     ก่อนแก้ไฟล์ใดครั้งแรก ให้เก็บบรรทัดเดิมไว้เพื่อคืนค่า ถ้าเวอร์ชัน plugin เปลี่ยน ให้ถือไฟล์ใหม่เป็นต้นฉบับ
  5. พิมพ์ค่าให้ shell function: ถ้าทำงาน ตั้ง `ANTHROPIC_BASE_URL=<url>` ถ้าไม่ทำงาน ไม่ตั้ง และพิมพ์ `⚠ Local AI ใช้ไม่ได้ สมาชิก Local AI ใช้ <รุ่นสำรอง>`
- `ANTHROPIC_DEFAULT_*_MODEL` ไม่ถูกแตะ Opus, Sonnet และ Haiku เป็นของ Claude จริงเสมอ
- `local_ai.py` พังเอง (เช่น อ่าน config ไม่ได้) → เปิด `claude` แบบไม่มี Local AI พร้อมแจ้งเตือน ห้ามทำให้ `uno` เปิดไม่ได้

### 3. ไฟล์ตั้งค่า `~/UNO/data/team-models.json` (ขยายจาก v0.5.53 เป็น version 2)
```json
{"version": 2,
 "members": {"developer": "local:Elysium", "doc-writer": "local:Genesis", "security-reviewer": "opus"},
 "local_fallback": "sonnet"}
```
- ค่าสมาชิกที่เพิ่มคือ `local:<ชื่อ>` (ชื่อเล่นใน LiteLLM) โดยชื่อต้องตรง `[A-Za-z0-9._:/-]{1,100}` และห้ามขึ้นต้นด้วย `claude`
- `local_fallback` รับได้ `sonnet` (ค่าเริ่มต้นเมื่อไม่มี key) | `opus` | `haiku` | `inherit`
- อ่าน version 1 ได้เหมือนเดิม เขียนกลับเป็น version 2 เสมอ
- ไฟล์เสียใช้กฎเดิม: ทุกคนเป็นอัตโนมัติ และ `local_ai.py` คืนบรรทัด `model:` เดิมทุกไฟล์

### 4. hook `guard_model.py` + skill `work`
- `scripts/team_models.py <id>` พิมพ์ `local` สำหรับสมาชิก Local AI
- skill บอก Uno ว่าสมาชิกพวกนี้**ห้ามใส่ `model:`** ในการเรียก (ให้ใช้ค่าจากไฟล์ agent)
- `guard_model` ปฏิเสธการเรียกสมาชิก Local AI ที่ใส่ `model:` ใดๆ พร้อมข้อความ "Mu ถูกตั้งให้ใช้ Local AI เรียกใหม่โดยไม่ใส่ model"

### 5. หน้าตั้งค่า (uno-report)
- ตัวเลือกของสมาชิกในหมวดทีม AI:
  - อัตโนมัติ / ตามตัวหลัก / Opus / Sonnet / Haiku
  - **<ชื่อ> (<โมเดล Ollama>)** เช่น "Elysium (qwen4:35b-a3b)" หนึ่งตัวเลือกต่อโมเดลใน `local-ai-state.json.models`
  - โมเดลที่ `tools` เป็น false แสดงแต่เลือกไม่ได้ พร้อมป้าย "เรียกเครื่องมือไม่ได้" เพราะสมาชิกทุกคนต้องอ่าน/แก้ไฟล์
- ค่าที่บันทึกไว้แล้วแต่ไม่มีในรายชื่อ (เช่น Ollama ปิดอยู่ตอนเปิด `uno` ครั้งล่าสุด) ยังแสดงและเลือกค้างไว้ได้ พร้อมป้าย "ไม่พบใน Local AI ล่าสุด"
- ช่องใหม่ **"ถ้า Local AI ใช้ไม่ได้ ให้ใช้"**: Sonnet (ค่าเริ่มต้น) / Opus / Haiku / ตามตัวหลัก
- แถบสถานะบนหัวหมวด: "Local AI: ทำงาน (เช็กล่าสุด <เวลา>)" / "ใช้ไม่ได้" / "ยังไม่ได้ตั้ง"
- uno-report **ไม่เรียก network เอง** อ่านแค่ `local-ai-state.json` จึงไม่ต้องเพิ่ม dependency HTTP client
- การบันทึกใช้ทางเดิมของ v0.5.52/51 (ปลดล็อก, ยืนยัน, atomic, `.bak`, ประวัติ)
- ข้อความในหน้าต่างยืนยัน: "มีผลเมื่อเปิด `uno` ครั้งถัดไป" เพราะไฟล์ agent ถูกเขียนตอนเปิดเท่านั้น

### 6. dashboard
- `trace_tokens.expected_model`: สมาชิก Local AI คาดหวัง `<Name>` เมื่อ `local-ai-state.up` เป็นจริง ไม่งั้นคาดหวังรุ่นสำรอง
- โมเดลที่ใช้จริงบันทึกเหมือนเดิม ใช้ชื่อ Local AI แสดงในการ์ดสมาชิก
- `local-ai-state.json` เสียหรือไม่มี → ไม่เตือนเรื่องโมเดลของสมาชิก Local AI (ไม่เดา)

### 7. ความปลอดภัยของงาน
- แผนบันทึกว่าสมาชิกคนไหนทำงานบน Local AI ด้วยโมเดลอะไร (แทน `backend:` เดิม)
- ถ้าสมาชิก Local AI แก้โค้ดในงานนั้น PR ใช้ `review: careful` เหมือนกฎ local เดิม

### 8. ลบ `uno-local`
- ONBOARDING: แทนหัวข้อ "Local models (Ollama)" ด้วย "Local AI" (LiteLLM, VPN, `UNO_LOCAL_AI_URL`, shell function `uno` ใหม่)
- `smoke_test.sh`: เปลี่ยนโหมด `local` เป็น `local-ai` (เช็ก LiteLLM, เรียกหนึ่งโมเดล Ollama ผ่าน LiteLLM, รัน `claude -p` หนึ่งครั้ง)
- `trace_tokens.py` docstring และ CHANGELOG: บอกวิธีย้าย
  - ลบ `uno-local` จาก `~/.zshrc`
  - `~/.claude-local` ลบเองได้
- `developer.md` ไม่มี `model:` แล้วตั้งแต่ v0.5.53 คู่มือบอกวิธีตั้ง Mu เป็น `local:<ชื่อ>` ในหน้าตั้งค่า

## ทดสอบก่อนเริ่ม (งานแรกของแผน, ทำบน Mac ของเจ้าของ)
ทุกข้อต้องผ่านก่อนเขียนโค้ดส่วนอื่น:
1. `claude` ที่ตั้ง `ANTHROPIC_BASE_URL=LiteLLM` และ login แบบ subscription ใช้ Opus/Sonnet ได้
   - ถ้าไม่ผ่าน → หยุด แล้วกลับมาคุยกันใหม่ (อาจต้องใช้ API key)
2. ทดสอบ**ทีละโมเดล** (Transcendence, Genesis, Elysium, Aether): agent ที่มี `model: <ชื่อ>` ถูกส่งผ่าน LiteLLM ไป Ollama และเรียกเครื่องมือได้ (อ่านไฟล์, แก้ไฟล์) บันทึกผลลง `supports_function_calling` ของโมเดลนั้น ตัวที่ไม่ผ่านยังอยู่ในรายชื่อแต่เลือกไม่ได้
3. ปิดโหมดคิดแล้วไม่เกิด error 32768 กับงานจริงหนึ่งงาน
4. ปิด Ollama ระหว่างที่ LiteLLM ยังทำงาน → fallback ไป Claude Sonnet ทำงานจริง

## ออกรุ่น
v0.5.55 (หลัง v0.5.53 และ v0.5.54):
- ทั้งหมดข้างบน
- คู่มือสองภาษา
- CHANGELOG
- ARCHITECTURE

## การตัดสินใจของผม (ตรวจได้)
- ชื่อไฟล์ `local-ai-state.json`, `scripts/local_ai.py` และตัวแปร `UNO_LOCAL_AI_URL`
- timeout 2 วินาที
- รายชื่อโมเดลมาจาก LiteLLM ไม่ใช่ Ollama ตรงๆ เพื่อให้เลือกได้เฉพาะโมเดลที่ LiteLLM รู้จัก
- PR เป็น `review: careful` เมื่อสมาชิก Local AI แก้โค้ด
- ห้ามชื่อโมเดล Local AI ขึ้นต้นด้วย `claude` เพื่อไม่ให้สับสนกับเส้นทางไป Anthropic

## เหลือให้ผู้สร้าง
- โครงสร้างโค้ดของ `local_ai.py`
- วิธีเก็บบรรทัด `model:` เดิม
- ข้อความแจ้งเตือนสองภาษา
- รายละเอียดของ config LiteLLM ตามเวอร์ชันที่เจ้าของติดตั้ง
