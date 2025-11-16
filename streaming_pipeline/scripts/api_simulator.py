
from flask import Flask, jsonify
import pandas as pd
import os
import random

app = Flask(__name__)

# Configuration - Paths to TSV files
TSV_FILE_PATHS = {
    "padchest": "/app/src/Padchest_classification.tsv",
    "mimic_report": "/app/src/MIMIC_classification_report-generation_train (1).tsv",
    "mimic_loc": "/app/src/MIMIC_classification-location_train.tsv",
    "mimic_sev": "/app/src/MIMIC_classification-severity_train.tsv",
    "chestx_det": "/app/src/ChestX_Det_localization.tsv",
}

# Dictionary to hold loaded DataFrames
data_frames = {}

def load_data():
    """Loads all specified TSV files into DataFrames."""
    global data_frames
    print("Loading data files...")
    for key, path in TSV_FILE_PATHS.items():
        if os.path.exists(path):
            print(f"  Loading {key} from {path}...")
            df = pd.read_csv(path, sep='\t', header=None)
            data_frames[key] = df
            print(f"    Loaded {len(df)} rows with {len(df.columns)} columns.")
        else:
            print(f"  Warning: File for {key} not found at {path}. Skipping.")
            data_frames[key] = pd.DataFrame()
    print("Data loading complete.")

def get_next_batch(batch_size=10):
    """
    Retrieves the next batch of records from the loaded data files.
    Visits ALL available files and randomly selects rows from EACH file that has data.
    This ensures data types specific to files are represented, with random instances within each file.
    """
    records = []

    # Filter out empty DataFrames
    available_keys = [k for k, df in data_frames.items() if not df.empty and len(df) > 0]
    if not available_keys:
        print("API: No data files available.")
        return []

    # Distribute batch_size evenly across available files
    base_records_per_file = batch_size // len(available_keys)
    extra_records = batch_size % len(available_keys)

    for key in available_keys:
        df = data_frames[key]
        
        # Determine how many records to pick from this specific file in this batch
        records_from_this_file = base_records_per_file
        if extra_records > 0:
            records_from_this_file += 1
            extra_records -= 1

        # Pick 'records_from_this_file' number of random rows from this specific file
        for _ in range(records_from_this_file):
            if len(df) > 0:
                # Randomly pick a row index from the current file
                random_idx = random.randint(0, len(df) - 1)
                row = df.iloc[random_idx]

                # Initialize record with defaults
                record = {
                    'image_id': '',
                    'report_text': '',
                    'labels': '',
                    'severity': '',
                    'location': '',
                    'source_file': key
                }

                # Map columns based on the EXACT structure shown in the data sample
                
                if key == "padchest":
                    # Structure: [col0: row_num, col1: index, col2: labels, col3: image_id]
                    # Example: [0, 1, "Emphysema", "6/214128984872345146666867668007032315222_7o4mt5.png"]
                    record['image_id'] = str(row.iloc[3])
                    record['labels'] = str(row.iloc[2])
                    
                elif key == "mimic_report":
                    # Structure: [col0: row_num, col1: index1, col2: index2, col3: report_text, col4: labels]
                    # BUT based on the output, it seems image_id might be missing or in different position
                    # Let me check the last column
                    # Actually looking at the data, there's NO image_id column shown!
                    # The structure appears to be: [row_num, index1, index2, report_text, labels]
                    # This file might not have image_id - we'll need to generate one or skip
                    if len(row) > 4:
                        record['report_text'] = str(row.iloc[3])
                        record['labels'] = str(row.iloc[4])
                        # Generate a synthetic image_id since this file doesn't have one
                        record['image_id'] = f"mimic_report_{random_idx}.jpg"
                    else:
                        continue  # Skip if not enough columns
                    
                elif key == "mimic_loc":
                    # Structure: [col0: row_num, col1: index1, col2: index2, col3: "label, location", col4: image_id]
                    # Example: [0, 1, 1, "atelectasis, right&base", "12345.jpg"]
                    if len(row) > 4:
                        record['image_id'] = str(row.iloc[4])
                        full_label = str(row.iloc[3])
                        
                        # Parse "label, location" format
                        parts = full_label.split(', ', 1)
                        if len(parts) > 1:
                            record['labels'] = parts[0].strip()
                            record['location'] = parts[1].strip()
                        else:
                            record['labels'] = full_label.strip()
                    else:
                        continue
                        
                elif key == "mimic_sev":
                    # Structure: [col0: row_num, col1: index1, col2: index2, col3: "label,severity", col4: image_id]
                    # Example: [0, 1, 1, "atelectasis,small&&effusion,small", "12345.jpg"]
                    if len(row) > 4:
                        record['image_id'] = str(row.iloc[4])
                        full_label = str(row.iloc[3])
                        
                        # Parse compound labels with severities
                        if '&&' in full_label:
                            # Multiple label,severity pairs
                            pairs = full_label.split('&&')
                            clean_labels = []
                            first_severity = ''
                            
                            for pair in pairs:
                                if ',' in pair:
                                    label_part, sev_part = pair.split(',', 1)
                                    clean_labels.append(label_part.strip())
                                    if not first_severity:
                                        first_severity = sev_part.strip()
                                else:
                                    clean_labels.append(pair.strip())
                            
                            record['labels'] = '&&'.join(clean_labels)
                            record['severity'] = first_severity
                        elif ',' in full_label:
                            # Single label,severity pair
                            label_part, sev_part = full_label.split(',', 1)
                            record['labels'] = label_part.strip()
                            record['severity'] = sev_part.strip()
                        else:
                            record['labels'] = full_label.strip()
                    else:
                        continue
                        
                elif key == "chestx_det":
                    # Structure: [col0: row_num, col1: index, col2: labels, col3: bbox, col4: image_id]
                    # Example: [0, 1, "Cardiomegaly", "387,415,751,624", "40003.jpg"]
                    if len(row) > 4:
                        record['image_id'] = str(row.iloc[4])
                        record['labels'] = str(row.iloc[2])
                    else:
                        continue

                # Clean up 'nan' values
                for k, v in record.items():
                    if pd.isna(v) or v == 'nan':
                        record[k] = ''

                # Validate that we have essential data
                if record['image_id'] and record['image_id'] != '':
                    # Check if image_id looks valid (contains file extension or is synthetic)
                    if any(ext in record['image_id'].lower() for ext in ['.jpg', '.png', '.jpeg']) or 'mimic_report_' in record['image_id']:
                        records.append(record)
                        print(f"API: ✓ Added from {key}: image_id={record['image_id'][:40]}..., labels={record['labels'][:40]}...")
                    else:
                        print(f"API: ✗ Invalid image_id from {key}: '{record['image_id'][:60]}' - skipping")

    # Shuffle the final batch list to mix records from different files
    random.shuffle(records)

    # Truncate to exact requested batch_size
    records = records[:batch_size]

    print(f"API: Serving batch of {len(records)} valid records (from {len(available_keys)} files).")
    return records


@app.route('/api/new-records', methods=['GET'])
def get_new_records():
    """API endpoint to fetch the next batch of records."""
    try:
        records = get_next_batch(batch_size=10)
        if not records:
            return jsonify({"records": [], "message": "No data files available or all are empty."}), 200
        return jsonify({"records": records}), 200
    except Exception as e:
        print(f"API Error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": "An error occurred while fetching records."}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    loaded_files = {k: len(v) for k, v in data_frames.items() if not v.empty}
    return jsonify({
        "status": "healthy",
        "files_loaded": len(loaded_files),
        "details": loaded_files
    }), 200

if __name__ == '__main__':
    load_data()
    app.run(host='0.0.0.0', port=5000, debug=False)


