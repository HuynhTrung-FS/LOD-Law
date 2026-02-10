from crawl.process_dictionary import process_and_insert_subjects, process_and_insert_topics, process_and_insert_tree_nodes_with_subjects
from crawl.process_vbqppl import process_vbqppl
from crawl.split_documents import process_split_documents
from crawl.utils.download_dictionary import download_and_extract_zip
from crawl.utils.extract_js_to_json import process_js_to_json_data

def crawl_data():
    print("Crawling started")
    try:
        # Step 1: Download và giải nén file zip
        # download_and_extract_zip()

        # Step 2: Xử lý dữ liệu từ file giải nén
        # process_js_to_json_data()

        # Step 3: Kiểm tra và import dữ liệu
        process_and_insert_topics()
        process_and_insert_subjects()

        process_and_insert_tree_nodes_with_subjects()

        # Step 4: Crawl vbqppl
        process_vbqppl()

        # Step 5: Split documents
        process_split_documents()

    except Exception as e:
        print(f"Error: {e}")