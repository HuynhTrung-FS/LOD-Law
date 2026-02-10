import requests
from bs4 import BeautifulSoup

from queries.law_queries import LawQueries
from utils.extract_vbqppl_to_graphdb import create_rdf_graph, insert_to_graphdb
import re

def process_and_insert(vbqppl_data):
    """Main method to process data and insert to GraphDB"""
    print(f"Processing {len(vbqppl_data)} documents...")
    
    # Create RDF graph
    rdf_graph = create_rdf_graph(vbqppl_data)
    print(f"Created RDF graph with {len(rdf_graph)} triples")
    
    # Insert to GraphDB
    success = insert_to_graphdb(rdf_graph)
    
    return success


def process_vbqppl():
    vbqppls = []
    count = 0
    empty_count = 0
    MAX_EMPTY = 50
    vbqppl_id = 1
    while True:
        print(f"Get data vbqppl_id {vbqppl_id}")
        url_content = f'https://vbpl.vn/TW/Pages/vbpq-toanvan.aspx?ItemID={vbqppl_id}'
        try:
            response = requests.get(url_content, timeout=100)
            if response.status_code != 200:
                print(f"Failed to fetch {vbqppl_id}: HTTP {response.status_code}, URL: {url_content}")
                empty_count += 1
                # If empty count exceeds MAX_EMPTY, break
                if empty_count >= MAX_EMPTY:
                    break
                continue

            print(f"Fetching {url_content}")
            soup = BeautifulSoup(response.content, 'html.parser')
            toanvan = soup.find('div', id="toanvancontent")
            if not toanvan:
                with open(r'./data/vbqppl_error.txt', 'a') as f:
                    f.write(f"{vbqppl_id}\n")
                print(f"Error fetching vbqppl_id {vbqppl_id}: No 'div#toanvancontent' found")
                continue

            # Tìm div.fulltext làm nội dung chính
            print("Finding div.fulltext")
            div_fulltext = soup.select_one('div.fulltext')
            print("div_fulltext content: ", div_fulltext)
            content_html = div_fulltext if div_fulltext else toanvan  # Nếu không có div.fulltext, dùng toanvan
            print("content_html content: ", content_html)

            print("Processing content")
            # Xử lý type
            type_html = None
            if toanvan.find("table"):
                next_elem = toanvan.find("table").next_sibling
                if next_elem and next_elem.name == "p" and next_elem.get("align") == "CENTER":
                    type_html = next_elem
                elif next_elem and next_elem.next_sibling:
                    type_html = next_elem.next_sibling
            else:
                # Tìm <p align="center"> đầu tiên trong toanvan
                center_p = toanvan.find("p", align="CENTER")
                print("center value: ", center_p)
                if center_p:
                    if "<br>" in center_p.text:
                        type_html = center_p.find("strong") or center_p
                    else:
                        type_html = center_p.find("span") or center_p

            # Xử lý number từ table trong div.fulltext hoặc toanvan
            print("Finding table")
            table_html = content_html.find("table") if content_html else None
            number = None
            if table_html:
                divs = table_html.find_all("div")
                print("divs content: ", divs)
                if len(divs) > 2 and ":" in divs[2].text:
                    extract_text = re.sub(r'\s+', '', divs[2].text)
                    number = extract_text.split(":")[1]
                elif divs:
                    number = divs[-1].text  # Lấy div cuối nếu không có ": "

            # check if vbqppl_id already exists
            clean_number = re.sub(r'[/\s]', '-', number) if number else str(vbqppl_id)
            vbqppl_tmp = LawQueries.get_document_by_uri("law:doc_" + clean_number)
            if vbqppl_tmp:
                print(f"vbqppl_id {vbqppl_id} already exists in database")
                continue
            print("Creating Vbqppl object")
            vbqppl = {
                "vbqppl_id": vbqppl_id,
                "content": content_html.text if content_html else toanvan.text,
                "html": str(content_html) if content_html else str(toanvan),
                "type": type_html.text if type_html else "",
                "number": number if number else ""
            }
            print("Created Vbqppl object:", vbqppl)
            vbqppls.append(vbqppl)

            if count % 10 == 0:
                process_and_insert(vbqppls)
                vbqppls.clear()
            count += 1
            print(f"Processed {count}")
        except Exception as e:
            print(f"Error fetching vbqppl_id {vbqppl_id}: {str(e)}")
            continue
        vbqppl_id += 1

    # Lưu các bản ghi còn lại
    process_and_insert(vbqppls)
    print("Successfully completed")

# if __name__ == "__main__":
#     result = LawQueries.get_document_by_uri("law:doc_24-LĐ-NĐ")
#     print(result)