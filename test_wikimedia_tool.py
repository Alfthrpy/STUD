import sys
import os

sys.path.insert(0, os.path.abspath('src'))
from stud_flow.tools.image_search_tool import ImageSearchTool

tool = ImageSearchTool(service="wikimedia")
print("Starting search for: 'Von Neumann Architecture Diagram'")
try:
    result = tool._run('Von Neumann Architecture Diagram')
    print("----- RESULT -----")
    print(result)
    print("\nStarting cache test search for: 'Machine Learning Model'")
    result2 = tool._run('Machine Learning Model')
    print("----- RESULT 2 -----")
    print(result2)

except Exception as e:
    print(f"Error: {e}")
