import re
import json
import os

# Đọc file JS an toàn với nhiều encoding
def read_js_file(filepath):
    encodings = ['utf-8', 'latin-1', 'utf-16', 'cp1252']

    for encoding in encodings:
        try:
            with open(filepath, 'r', encoding=encoding) as file:
                return file.read()
        except UnicodeDecodeError:
            continue

    raise Exception("Không thể đọc file với bất kỳ encoding nào")

# Tách JSON từ JS
def extract_json_from_js(js_content, output_dir):
    patterns = [
        r'var\s+(\w+)\s*=\s*(\[.*?\]);',
        r'var\s+(\w+)\s*=\s*(\[.*?\])(?=;|\n|$)',
        r'var\s+(\w+)\s*=\s*(\[.*?\])\s*;',
    ]

    variables = []
    for pattern in patterns:
        variables = re.findall(pattern, js_content, re.MULTILINE | re.DOTALL)
        if variables:
            break

    print(f"Tìm thấy {len(variables)} biến chứa dữ liệu JSON")

    # KHÔNG TỰ TẠO – kiểm tra thư mục
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(
            f"Thư mục output không tồn tại: {output_dir}"
        )

    # Xử lý từng biến JSON
    for var_name, json_str in variables:
        try:
            json_str = json_str.strip()

            # Parse JSON
            try:
                parsed_json = json.loads(json_str)
            except json.JSONDecodeError:
                json_str = json_str.replace("'", '"')
                parsed_json = json.loads(json_str)

            filename = os.path.join(output_dir, f"{var_name}.json")

            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(parsed_json, f, ensure_ascii=False, indent=2)

            print(f"Đã tạo file: {filename}")

        except Exception as e:
            print(f"Lỗi xử lý {var_name}: {e}")

def process_js_to_json_data():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    js_filepath = os.path.join(base_dir, "data", "phap-dien", "jsonData.js")
    output_dir = os.path.join(base_dir, "data", "phap-dien")

    print("Đang đọc file:", js_filepath)

    # Kiểm tra file JS tồn tại
    if not os.path.isfile(js_filepath):
        raise FileNotFoundError(f"Không tìm thấy file JS: {js_filepath}")

    try:
        js_content = read_js_file(js_filepath)
        extract_json_from_js(js_content, output_dir)
    except Exception as e:
        print(f"Lỗi: {e}")
