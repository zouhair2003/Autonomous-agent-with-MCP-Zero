import os
import json
# Chemin du prompt template
PROMPT_PATH = os.path.join(os.path.dirname(__file__), 'server_summary.prompt')



# Nouveau : dossier unique contenant tous les fichiers markdown
READMES_FOLDER = os.path.join(os.path.dirname(__file__), "readmes")

# Dossier de sortie
OUTPUT_ROOT = os.path.join(os.path.dirname(__file__), 'output')

# Lire le prompt template
with open(PROMPT_PATH, 'r', encoding='utf-8') as f:
    prompt_template = f.read()

def extract_info_for_readme(readme_path):
    with open(readme_path, 'r', encoding='utf-8') as f:
        readme_content = f.read()
    prompt = prompt_template.replace('<|README_FILE_PLACEHOLDER|>', readme_content)
    #logic here for calling llm to generate a server and tools json description from readme files
    
   

    



def get_embedding(text):
    #embedding model and logic here
    pass

def main():
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    all_results = []

    for fname in os.listdir(READMES_FOLDER):
        if not fname.endswith('.md'):
            continue

        readme_path = os.path.join(READMES_FOLDER, fname)
        print(f"Processing {readme_path} ...")
        result = extract_info_for_readme(readme_path)

        if not result or not result.strip():
            print(f"[EMPTY RESPONSE] {readme_path}")
            continue

        try:
            # 🔹 Nettoyage du JSON si jamais il y a du texte autour
            start = result.find("{")
            end = result.rfind("}")
            if start != -1 and end != -1:
                clean_result = result[start:end+1]
            else:
                clean_result = result

            parsed = json.loads(clean_result)

            # 🔹 Ajout des embeddings
            if "server_description" in parsed and parsed["server_description"]:
                parsed["description_embedding"] = get_embedding(parsed["server_description"])

            if "server_summary" in parsed and parsed["server_summary"]:
                parsed["summary_embedding"] = get_embedding(parsed["server_summary"])

            if "tools" in parsed:
                for tool in parsed["tools"]:
                    if "description" in tool and tool["description"]:
                        tool["description_embedding"] = get_embedding(tool["description"])

            all_results.append(parsed)

        except Exception as e:
            print(f"[JSON ERROR] {readme_path}: {e}")
            # 🔹 Debug rapide
            print("RAW RESULT:", result[:300])
            all_results.append({"file": fname, "raw_result": result})

    # 🔹 Sauvegarde dans un seul fichier global
    out_path = os.path.join(OUTPUT_ROOT, "all_servers.json")
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)

    print(f"✅ Sauvegarde terminée : {out_path}")



if __name__ == "__main__":
    main()
