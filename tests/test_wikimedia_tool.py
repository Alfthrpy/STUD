import sys
import os
from dotenv import load_dotenv

# Setup path agar bisa import dari folder src
sys.path.insert(0, os.path.abspath('src'))
load_dotenv() # Load .env file untuk API keys

from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool

tool = GenerateMermaidDiagramTool()

print("="*50)
print("TEST 1: Formal Diagram (Sequence Diagram untuk TCP)")
print("="*50)
desc_1 = "Create an educational Mermaid diagram for beginner computer science students explaining a Linked List with a head pointer, three sequential nodes (10 → 25 → 42), each node showing data and next fields, arrows connecting nodes left-to-right, ending with null, emphasizing pointer-based structure and readability over technical detail, with minimal labels and no visual clutter."
try:
    result_1 = tool._run(diagram_description=desc_1, diagram_type="sequenceDiagram")
    print("\nRESULT:\n")
    print(result_1)
except Exception as e:
    print(f"Error: {e}")

print("\n\n" + "="*50)
print("TEST 2: Informal / Analogi (Mindmap)")
print("="*50)
desc_2 = "A mindmap explaining how memory works like a desk. Root: Memory. Branches: Short-term (like the desk surface), Long-term (like the filing cabinet)."
try:
    # Membiarkan tipe ke "auto" agar LLM yang menentukan
    result_2 = tool._run(diagram_description=desc_2, diagram_type="auto")
    print("\nRESULT:\n")
    print(result_2)
except Exception as e:
    print(f"Error: {e}")