from node_s import DecideNode,ToolMactherNode,ExecuteToolNode
from pocketflow import  Flow

def create_flow():
    decide_node=DecideNode()
    Tool_Matcher_Node=ToolMactherNode()
    execute_node=ExecuteToolNode()


    decide_node - "tool_matcher" >> Tool_Matcher_Node
    Tool_Matcher_Node - "decide" >> decide_node 
    decide_node - "execute" >> execute_node
    decide_node - "default" >> None
    execute_node-"decide" >> decide_node
    decide_node-"decide" >> decide_node
    flow = Flow(start=decide_node)

    return Flow(start=decide_node)


