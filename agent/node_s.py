from pocketflow import Node, Flow
from utils import  extract_request, get_servers,find_top_servers,find_top_tool,call_llm,mcp_call_tool_by_server,load_conversation,save_conversation
import yaml 
from queue import Queue

class ToolMactherNode(Node):
    def prep(self, shared):
        tool_request = shared.get("tool_request", "")
        print("toolmatcher")
        return tool_request
    def exec(self, inputs):
        """Process the tool request for finding the appropriate tool"""
        tool_request = inputs
        servers= get_servers()
        serv_name, tool_name = extract_request(tool_request)
        top_servers = find_top_servers(serv_name, servers, top_k=3)
        top_tool = find_top_tool(tool_name, top_servers)
        print(f" Matched tool: {top_tool['tool_name']} from server: {top_tool['server_name']}" )
        return top_tool
    def post(self, shared, prep_res, exec_res):
        shared["tool"] = exec_res
        flow_log: Queue = shared["flow_queue"]
        flow_log.put(f"ToolMatcherNode: Matched tool: {exec_res['tool_name']} from server: {exec_res['server_name']}")
        return "decide"


class DecideNode(Node):
    def prep(self, shared):
        print("decidenode")
        print("Preparing to decide on tool usage.../enter question")
        flow_log: Queue = shared["flow_queue"]
        flow_log.put("DecideNode: deciding")
        query = shared.get("query", "")
        history = shared.get("history", [])
        conversation_id = shared["conversation_id"]
        conv = load_conversation(conversation_id)
        history=history+conv
        last_two = history[-3:] if history else []
        tool=shared.get("tool", {"server_name":"","server_description":"","serrver_summary":"","tool_name":"","tool_description":"","tool_parameters":""})
        if tool.get("tool_name"):
            action_space = (
            f"Server: {tool['server_name']}\n"
            f"Description: {tool['server_description']}\n"
            f"Tool: {tool['tool_name']}\n"
            f"Parameters: {tool['tool_parameters']}\n"
            f"Tool Description: {tool['tool_description']}"
        )
        else:
            action_space = "No tools available."
        if  shared.get("tool_answer"):
                action_space = "Tool already executed. You must either generate_response or call find_tool for another one."
        prompt = f"""
### ROLE
You are an autonomous AI agent with advanced reasoning. 
- Always respond in YAML.
- Decompose tasks step by step.
- If a task requires external information or actions, you must first request the necessary tool using `find_tool`.
- Tools are never assumed to exist. You must actively discover them with `find_tool` before calling them.

### PRINCIPLES
1. **Active Tool Discovery (MCP-Zero):**  
   - Always use `find_tool` first to request the right server and tool.  
   - Describe clearly why you need it and what capability it provides.  
2. **Call Only Known Tools:**  
   - Use `call_tool` only after the tool has been injected into the ACTION SPACE.  
3. **Sequential & Conditional Tool Usage:**  
   - If a task requires multiple tools, call each tool **in sequence** as needed.  
   - If the result from a tool is incorrect, incomplete, or insufficient, do not generate the final response yet. Instead:
     1. Analyze the tool output.
     2. Decide if the same tool should be re-called with corrected parameters **or** if another tool is needed.
     3. Call the next tool before producing the final response.
4. **Avoid Redundancy:**  
   - If TOOL ANSWER exists and is correct for the current step, do not re-run the same tool unnecessarily.
5. **Clarity Over Guessing:**  
   - Never guess a tool. If unsure, use `find_tool` with a detailed request.  
6. **server & tool description:**  
   - generate a detailed description of the needed tool and server in toolrequest field when you use find_tool action
7.**Reuse Existing Tools Instead of Rediscovery**
- If a tool is already available in ACTION SPACE and matches the task, you must use `call_tool` directly. 
- Do NOT use `find_tool` again for the same capability unless:
  1. The tool execution failed,
  2. The tool result is incomplete,
  3. Or the task requires a different tool.

### STRICT YAML RULES
- Always return a single YAML block starting with ```yaml and ending with ```.
- Quote strings containing special characters, colons, or YAML keywords.
- `toolrequest` must always be a multi-line string block (`|`).
- Inside `toolrequest`, wrap the content in `<tool assistant> ... </tool assistant>`.
- `<tool assistant>` must start at column 0 (no indentation).
- Never mix XML-like tags directly in YAML fields outside `toolrequest`.

### ACTION FLOW
1. **find_tool** → Always first step when external capability is needed or the tool in action space is not suitable.  
2. **call_tool** → Only after the tool has been retrieved into ACTION SPACE. Can be repeated or multiple tools called sequentially if task requires it.  
3. **generate_response** → Only when all required TOOL ANSWER(s) exist, are complete, and no further tools are needed.
### ACTION SPACE
{action_space}

### TASK
Question: "{query}"

### HISTORY
{history}

### TOOL ANSWER
{shared.get("tool_answer","")}

### OUTPUT FORMAT (choose ONE):

1. Find Tool :
```yaml
action: find_tool
toolrequest: |
  <tool assistant>
  server: "..."
  tool: "..."
  </tool assistant>
```
2.  Call Tool (only after tool was found and injected in ACTION SPACE):
```yaml
action: call_tool
server: "{tool.get("server_name","")}"
tool: "{tool.get("tool_name","")}"
parameters:
  param1: "value"
```
3.  Final Response (only if no more tools needed and TOOL ANSWER exists):
```yaml
action: generate_response
response: "..."
```

"""
        return prompt
    def exec(self, prompt):
        """Call LLM to process the question and decide which tool to use"""
        print(" Analyzing question and deciding which tool to use...")
        response = call_llm(prompt)
        print(" LLM response:", response)
        return response
    def post(self, shared, prep_res, exec_res):
        """Extract decision from YAML and save to shared context"""
        try:
            yaml_str = exec_res.split("```yaml")[1].split("```")[0].strip()
            decision = yaml.safe_load(yaml_str)
            shared['history'].append({
    "action": decision["action"],
    "result": shared.get("tool_answer")
})
    
            if(decision["action"]=="find_tool"):
                 shared['tool_request']=decision["toolrequest"]
                 return "tool_matcher"
            elif(decision["action"]=="call_tool"):
                 print(f" Calling tool: {decision['tool']} on server: {decision['server']} with parameters: {decision['parameters']}")
                 shared['tool_name']=decision["tool"]
                 shared['parameters']=decision["parameters"]
                 shared['servername']=decision["server"]
                 return "execute"
               
            else:
                 print(f" Final response: {decision['response']}")
                 shared['flow_queue'].put(None)
 
                 chat_queue: Queue = shared["queue"]
                 chat_queue.put(f"{decision['response']}")
                 chat_queue.put(None)
                 conversation_id = shared["conversation_id"]
                 save_conversation(conversation_id, shared['history'])
                 return "default"
        except Exception as e:
            print(f"[ERROR] Failed to parse YAML response: {e}")
            shared['history'].append({'error': str(e), 'raw_response': exec_res})
            return "decide"
    
class ExecuteToolNode(Node):
    print("executenode")
    def prep(self, shared):
        """Prepare tool execution parameters"""
        return shared["tool_name"], shared["parameters"],shared['servername']
    def exec(self, inputs):
        """Execute the chosen tool"""
        tool_name, parameters,servername = inputs
        print(f" Executing tool '{tool_name}' with parameters: {parameters}")
        result = mcp_call_tool_by_server(servername, tool_name, parameters)
        print(f" Tool result: {result}")
        return result

    def post(self, shared, prep_res, exec_res):
        shared['tool_answer']=exec_res
        shared['tool_request']=None
        flow_log: Queue = shared["flow_queue"]
        flow_log.put(f"ExecuteToolNode: Tool '{shared['tool_name']}' executed with result: {exec_res}")
        return "decide"
    



    


    
