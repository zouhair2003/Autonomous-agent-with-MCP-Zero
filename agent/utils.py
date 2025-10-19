import re
import json
import numpy as np
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import json
import yaml




def get_embedding(text):
    #embedding logic and model here
    pass


def call_llm(prompt):
    #  logic for calling llm model here
    pass

     

def extract_request(text):
    # Cas avec balises <tool assistant>
    pattern = r'<tool assistant>\s*server:\s*(.*?)\s*tool:\s*(.*?)\s*</tool assistant>'
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip(), match.group(2).strip()

    # Cas YAML (clé server / tool)
    try:
        parsed = yaml.safe_load(text)
        if isinstance(parsed, dict) and "toolrequest" in parsed:
            req = parsed["toolrequest"]
            if isinstance(req, dict):
                return req.get("server"), req.get("tool")
    except Exception:
        pass

    return None, None


def get_servers():
    with open('../mcp_build_tools_dataset/output/all_servers.json', 'r') as f:
        servers= json.load(f)
    return servers

def cosine_sim(vec1, vec2):
    """Calcule la similarité cosinus entre deux vecteurs."""
    vec1 = np.array(vec1)
    vec2 = np.array(vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return np.dot(vec1, vec2) / (norm1 * norm2)


def find_top_servers(server_desc, servers, top_k=5):
    """
    Trouve les top-k serveurs pertinents à partir d'une description.

    Args:
        server_desc (str): Description du serveur demandé (ex: "Filesystem")
        servers (list): Liste des serveurs avec leurs embeddings
        top_k (int): Nombre de serveurs à retourner

    Returns:
        list: Top-k serveurs avec leurs scores
    """
    # Génère l'embedding de la description
    server_embedding = get_embedding(server_desc)
    
    scores = []
    for server in servers:
        # Vérifie que les embeddings existent
        desc_emb = server.get("description_embedding")
        sum_emb = server.get("summary_embedding")
        
        if desc_emb is None:
            continue
            
        # Calcule la similarité avec la description
        desc_sim = cosine_sim(server_embedding, desc_emb)
        
        # Si un résumé existe, calcule aussi sa similarité
        sum_sim = 0
        if sum_emb is not None:
            sum_sim = cosine_sim(server_embedding, sum_emb)
        
        # Prend le meilleur des deux
        score = max(desc_sim, sum_sim)
        
        scores.append({
            "server": server,
            "score": score
        })
    
    # Trie par score décroissant et prend les top-k
    top_servers = sorted(scores, key=lambda x: x["score"], reverse=True)[:top_k]
    
    return top_servers


def find_top_tool(tool_desc, top_servers):
    """
    Trouve le meilleur outil parmi les serveurs sélectionnés.

    Args:
        tool_desc (str): Description de l'outil demandé (ex: "Read file by filename")
        top_servers (list): Liste des serveurs pertinents (sortie de find_top_servers)

    Returns:
        dict: Le meilleur outil avec ses infos et son score
    """
    # Génère l'embedding de la description de l'outil
    tool_embedding = get_embedding(tool_desc)
    
    tool_scores = []
    
    for server_info in top_servers:
        server = server_info["server"]
        server_score = server_info["score"]
        
        # Vérifie que le serveur a des outils
        if "tools" not in server or not server["tools"]:
            continue
            
        for tool in server["tools"]:
            tool_emb = tool.get("description_embedding")
            if tool_emb is None:
                continue
                
            # Similarité entre la demande et la description de l'outil
            tool_sim = cosine_sim(tool_embedding, tool_emb)
            
            # Score combiné (comme dans l'équation 1 du papier)
            final_score = (server_score * tool_sim) * max(server_score, tool_sim)
            
            tool_scores.append({
                "tool": tool,
                "server": server,
                "server_score": server_score,
                "tool_score": tool_sim,
                "final_score": final_score
            })
    
    # Trie par score final décroissant et prend le top-1
    if not tool_scores:
        return None
        
    top_tool = sorted(tool_scores, key=lambda x: x["final_score"], reverse=True)[0]
    
    return {
        "server_name":top_tool['server']["server_name"],
        "server_description":top_tool['server']["server_description"],
        "server_summary":top_tool['server']["server_summary"],
        "tool_name":top_tool["tool"]["name"],
        "tool_description":top_tool["tool"]["description"],
        "tool_parameters":top_tool["tool"]["parameter"]
        }
def mcp_call_tool_by_server(server_name, tool_name, arguments=None, config_path="server_config.json"):
    with open(config_path, "r") as f:
        servers = json.load(f)["mcpServers"]
    server = servers[server_name]

    async def _call_tool():
        server_params = StdioServerParameters(
            command=server["command"],
            args=server["args"]
        )
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments)
                return result.content[0].text

    return asyncio.run(_call_tool())


conversation_cache = {}


def load_conversation(conversation_id: str):
    print(f"Loading conversation {conversation_id}")
    return conversation_cache.get(conversation_id, [])


def save_conversation(conversation_id: str, session: dict):
    print(f"Saving conversation {session}")
    conversation_cache[conversation_id] = session