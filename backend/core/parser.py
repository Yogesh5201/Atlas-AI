import os
import tree_sitter
import tree_sitter_python
import tree_sitter_javascript
import tree_sitter_typescript
import tree_sitter_java

class ParserService:
    def __init__(self):
        try:
            self.languages = {
                "python": tree_sitter.Language(tree_sitter_python.language()),
                "javascript": tree_sitter.Language(tree_sitter_javascript.language()),
                "typescript": tree_sitter.Language(tree_sitter_typescript.language_typescript()),
                "tsx": tree_sitter.Language(tree_sitter_typescript.language_tsx()),
                "java": tree_sitter.Language(tree_sitter_java.language())
            }
        except Exception:
            # Fallback for older tree-sitter versions
            self.languages = {
                "python": tree_sitter.Language(tree_sitter_python.language(), "python"),
                "javascript": tree_sitter.Language(tree_sitter_javascript.language(), "javascript"),
                "typescript": tree_sitter.Language(tree_sitter_typescript.language_typescript(), "typescript"),
                "tsx": tree_sitter.Language(tree_sitter_typescript.language_tsx(), "tsx"),
                "java": tree_sitter.Language(tree_sitter_java.language(), "java")
            }
        self.parsers = {}
        for name, lang in self.languages.items():
            try:
                parser = tree_sitter.Parser(lang)
            except TypeError:
                # Fallback for older versions
                parser = tree_sitter.Parser()
                parser.set_language(lang)
            self.parsers[name] = parser

    def parse_file(self, file_path: str, language: str):
        if language not in self.parsers:
            raise ValueError(f"Unsupported language: {language}")
            
        with open(file_path, "rb") as f:
            code = f.read()
            
        tree = self.parsers[language].parse(code)
        return tree

parser_service = ParserService()
