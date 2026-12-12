from flask import Flask, request, render_template_string

app = Flask(__name__)

OPCODES = {
    "NOP":     0b0000,
    "ADD":     0b0001,
    "SUB":     0b0010,
    "LDI":     0b0011,
    "AND":     0b0100,
    "OR":      0b0101,
    "XOR":     0b0110,
    "CMP":     0b0111,
    "LOAD":    0b1000,
    "STORE":   0b1001,
    "IN":      0b1010,
    "OUT":     0b1011,
    "JMP":     0b1100,
    "JZ":      0b1101,
    "JC":      0b1110,
    "BOOT_OS": 0b1111,
    "HLT":     0b1111,
}

REGS = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}

# Проверенная 6-битная кодировка твоего монитора + цвет 11 (192)
CHAR_MAP = {
    'a': 1, 'b': 2, 'c': 3, 'd': 4, 'e': 5, 'f': 6, 'g': 7, 'h': 8,
    'i': 9, 'j': 10, 'k': 11, 'l': 12, 'm': 13, 'n': 14, 'o': 15, 'p': 16,
    'q': 17, 'r': 18, 's': 19, 't': 20, 'u': 21, 'v': 22, 'w': 23, 'x': 24,
    'y': 25, 'z': 26, ' ': 32, '.': 46, ':': 58,
    '0': 48, '1': 49, '2': 50, '3': 51, '4': 52, '5': 53, '6': 54, '7': 55, '8': 56, '9': 57
}

program_bytes = [(0, 0)]  # Список кортежей (hi_byte, lo_byte)
current_index = 0
last_asm = """LDI R1, 0
LDI R2, 1
LDI R0, 'r'
OUT R0, R1
ADD R1, R2
LDI R0, 'u'
OUT R0, R1
ADD R1, R2
LDI R0, 's'
OUT R0, R1
ADD R1, R2
OUT R0, R1
ADD R1, R2
LDI R0, 'i'
OUT R0, R1
ADD R1, R2
LDI R0, 'a'
OUT R0, R1
ADD R1, R2
LDI R0, 'n'
OUT R0, R1
BOOT_OS"""

def parse_imm(token, color_bits=0b11):
    token = token.strip()
    if len(token) == 3 and token.startswith("'") and token.endswith("'"):
        ch = token[1].lower()
        code6 = CHAR_MAP.get(ch, 32)
        return (color_bits << 6) | (code6 & 0x3F)
    if token.startswith("0b"):
        return int(token, 2) & 0xFF
    if token.startswith("0x"):
        return int(token, 16) & 0xFF
    return int(token) & 0xFF

def compile_code(code_text):
    compiled = []
    for line in code_text.splitlines():
        line = line.split(";")[0].split("//")[0].strip()
        if not line:
            continue
        parts = line.replace(",", " ").split()
        mnem = parts[0].upper()
        if mnem not in OPCODES:
            raise ValueError(f"Неизвестная команда: {mnem}")
        op = OPCODES[mnem]
        rx, ry, imm = 0, 0, 0

        if mnem in ("NOP", "BOOT_OS", "HLT"):
            pass
        elif mnem in ("JMP", "JZ", "JC"):
            imm = parse_imm(parts[1], color_bits=0)
        elif mnem in ("LDI", "LOAD", "STORE", "IN"):
            rx = REGS[parts[1].upper()]
            imm = parse_imm(parts[2])
        else:  # ADD, SUB, AND, OR, XOR, CMP, OUT
            rx = REGS[parts[1].upper()]
            ry = REGS[parts[2].upper()]

        hi = (op << 4) | (rx << 2) | ry
        lo = imm
        compiled.append((hi, lo))
    return compiled if compiled else [(0, 0)]

HTML_PAGE = """
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>ALFUS INC. — Build Logic Flasher</title>
  <style>
    body { background: #121417; color: #e6edf3; font-family: monospace; padding: 20px; max-width: 800px; margin: auto; }
    textarea { width: 100%; height: 320px; background: #1c2128; color: #7ee787; border: 1px solid #30363d; padding: 12px; font-size: 15px; }
    button { background: #238636; color: white; border: none; padding: 10px 18px; font-size: 15px; cursor: pointer; margin-top: 10px; border-radius: 6px; }
    button.reset { background: #da3633; margin-left: 10px; }
    .box { background: #161b22; border: 1px solid #30363d; padding: 12px; margin-top: 15px; border-radius: 6px; }
    table { width: 100%; border-collapse: collapse; margin-top: 10px; }
    td, th { border-bottom: 1px solid #30363d; padding: 6px; text-align: left; }
  </style>
</head>
<body>
  <h2>ALFUS INC. — Компилятор и HTTP-программатор EEPROM</h2>
  <form method="post" action="/">
    <textarea name="code">{{ code }}</textarea><br>
    <button type="submit">Скомпилировать и сбросить на Адрес 0</button>
    <button type="submit" name="action" value="reset" class="reset">Сброс указателя (PC = 0)</button>
  </form>
  {% if error %}<div class="box" style="color:#ff7b72;">Ошибка: {{ error }}</div>{% endif %}
  <div class="box">
    <b>Текущий адрес передачи:</b> {{ idx }} из {{ total - 1 }} |
    <b>HI:</b> {{ cur_hi }} (<code>{{ '{:08b}'.format(cur_hi) }}</code>) |
    <b>LO:</b> {{ cur_lo }} (<code>{{ '{:08b}'.format(cur_lo) }}</code>)
  </div>
  <div class="box">
    <b>Ссылки для HTTP Transmitter в Build Logic:</b><br>
    1. Старший байт (HI): <code>{{ host }}hi</code><br>
    2. Младший байт (LO): <code>{{ host }}lo</code><br>
    3. Шаг на след. строку (+1): <code>{{ host }}next</code>
  </div>
  <table>
    <tr><th>Адрес</th><th>HI (BIN)</th><th>LO (BIN)</th><th>HEX</th></tr>
    {% for i, (h, l) in enumerate(prog) %}
    <tr style="{{ 'background:#1f3a2e;' if i == idx else '' }}">
      <td>{{ i }}</td>
      <td>{{ '{:08b}'.format(h) }} ({{ h }})</td>
      <td>{{ '{:08b}'.format(l) }} ({{ l }})</td>
      <td>{{ '{:02X}{:02X}'.format(h, l) }}</td>
    </tr>
    {% endfor %}
  </table>
</body>
</html>
"""

@app.route("/", methods=["GET", "POST"])
def index():
    global program_bytes, current_index, last_asm
    error = None
    if request.method == "POST":
        if request.form.get("action") == "reset":
            current_index = 0
        else:
            last_asm = request.form.get("code", "")
            try:
                program_bytes = compile_code(last_asm)
                current_index = 0
            except Exception as e:
                error = str(e)
    hi, lo = program_bytes[current_index]
    return render_template_string(
        HTML_PAGE, code=last_asm, prog=program_bytes, idx=current_index,
        total=len(program_bytes), cur_hi=hi, cur_lo=lo, host=request.host_url,
        error=error, enumerate=enumerate
    )

@app.route("/hi")
def get_hi():
    return str(program_bytes[current_index][0])

@app.route("/lo")
def get_lo():
    return str(program_bytes[current_index][1])

@app.route("/next")
def step_next():
    global current_index
    if current_index + 1 < len(program_bytes):
        current_index += 1
        return "1"
    return "0"  # Конец программы

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
