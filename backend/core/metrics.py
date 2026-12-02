class MetricsExtractor:
    """Extracts McCabe and Halstead source-code complexity metrics from Tree-sitter ASTs."""

    DECISION_NODES = {
        "if_statement", "elif_clause", "else_if_clause",
        "for_statement", "for_in_statement", "enhanced_for_statement", "for_in_clause",
        "while_statement", "do_statement",
        "case_clause", "switch_case", "switch_label", "switch_rule",
        "catch_clause", "except_clause",
        "conditional_expression", "ternary_expression",
        "boolean_operator",
    }

    ESSENTIAL_NODES = {
        "break_statement", "continue_statement", "return_statement",
        "raise_statement", "throw_statement",
    }

    CALL_NODES = {
        "call", "call_expression", "method_invocation",
        "new_expression", "object_creation_expression",
    }

    SKIP_HALSTEAD_TOKENS = {
        "(", ")", "[", "]", "{", "}", ",", ":", ";", ".",
        "comment", "line_comment", "block_comment", "\n", '"', "'",
    }

    @classmethod
    def _has_call(cls, node) -> bool:
        if node.type in cls.CALL_NODES:
            return True
        return any(cls._has_call(child) for child in node.children)

    @staticmethod
    def calculate_loc(content_str: str) -> int:
        non_empty = [line for line in content_str.splitlines() if line.strip()]
        return len(non_empty) if non_empty else len(content_str.splitlines())

    @classmethod
    def calculate_cyclomatic_complexity(cls, tree_node, language: str = "python") -> int:
        complexity = 1

        def traverse(node):
            nonlocal complexity
            if node.type in cls.DECISION_NODES:
                complexity += 1
            elif node.type == "binary_expression":
                for child in node.children:
                    if child.type in ("&&", "||"):
                        complexity += 1
            for child in node.children:
                traverse(child)

        traverse(tree_node)
        return complexity

    @classmethod
    def calculate_essential_complexity(cls, tree_node, cyclomatic: int = None) -> int:
        raw_essential = 1

        def traverse(node):
            nonlocal raw_essential
            if node.type in cls.ESSENTIAL_NODES:
                raw_essential += 1
            for child in node.children:
                traverse(child)

        traverse(tree_node)
        if cyclomatic is not None:
            return min(cyclomatic, raw_essential)
        return raw_essential

    @classmethod
    def calculate_design_complexity(cls, tree_node, cyclomatic: int = None) -> int:
        # McCabe design complexity iv(g): decision paths containing module/function calls,
        # bounded by total cyclomatic complexity v(g) (1 <= iv(g) <= v(g)).
        design_paths = 1

        def traverse(node):
            nonlocal design_paths
            if node.type in cls.DECISION_NODES and cls._has_call(node):
                design_paths += 1
            elif node.type == "binary_expression":
                if any(c.type in ("&&", "||") for c in node.children) and cls._has_call(node):
                    design_paths += 1
            for child in node.children:
                traverse(child)

        traverse(tree_node)
        if cyclomatic is not None:
            return min(cyclomatic, design_paths)
        return design_paths

    @classmethod
    def calculate_halstead_length(cls, tree_node) -> int:
        n = 0

        def traverse(node):
            nonlocal n
            if not node.children and node.type not in cls.SKIP_HALSTEAD_TOKENS:
                n += 1
            for child in node.children:
                traverse(child)

        traverse(tree_node)
        return n
