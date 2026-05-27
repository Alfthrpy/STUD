# No pytest imports
from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool

def test_auto_correct_arrow():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart TD
    A -> B
    B ->|edge label| C
    """
    cleaned = tool._clean_and_validate(dsl)
    # Check that -> is corrected to -->
    assert "A --> B" in cleaned
    assert "B -->|edge label| C" in cleaned

def test_strip_html_tags():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart TD
    A[<b>Node Title</b><br/>Subtitle] --> B
    """
    cleaned = tool._clean_and_validate(dsl)
    assert "<b>" not in cleaned
    assert "<br/>" not in cleaned
    assert "Node Title Subtitle" in cleaned

def test_valid_syntax_passes():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart LR
    A["TCP (Transmission Control Protocol)"] --> B[Simple Label]
    """
    cleaned = tool._clean_and_validate(dsl)
    assert "TCP (Transmission Control Protocol)" in cleaned

def test_unquoted_special_chars_throws():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart LR
    A[TCP (Transmission Control Protocol)] --> B
    """
    try:
        tool._clean_and_validate(dsl)
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "special characters" in str(e)
        assert "double quotes" in str(e)

def test_unclosed_quotes_throws():
    tool = GenerateMermaidDiagramTool()
    dsl = """flowchart LR
    A["Unclosed Label] --> B
    """
    try:
        tool._clean_and_validate(dsl)
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "Unclosed double quotes" in str(e)

if __name__ == "__main__":
    import sys
    # Run the tests directly if executed
    try:
        test_auto_correct_arrow()
        test_strip_html_tags()
        test_valid_syntax_passes()
        test_unquoted_special_chars_throws()
        test_unclosed_quotes_throws()
        print("All GenerateMermaidDiagramTool tests passed successfully!")
    except Exception as e:
        print("Test failed:", e)
        sys.exit(1)
