import os
import re


class SecurityAnalyzer:
    @staticmethod
    def run_static_analysis(repo_path: str):
        """
        Runs deterministic static analysis using regex patterns for secrets and risky patterns.
        Returns a list of security findings.
        """
        if not os.path.exists(repo_path):
            return []

        findings = []

        RULES = [
            ("AWS Access Key", r"AKIA[0-9A-Z]{16}", "CRITICAL", "Secret Exposure"),
            ("Private Key Block", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "CRITICAL", "Secret Exposure"),
            ("GitHub Personal Access Token", r"gh[pousr]_[A-Za-z0-9_]{36}", "CRITICAL", "Secret Exposure"),
            ("Google / Gemini API Key", r"AIza[0-9A-Za-z\-_]{35}", "CRITICAL", "Secret Exposure"),
            ("Generic API Key / Secret", r"(?i)(?:api_key|apikey|secret_key|client_secret|auth_token)\s*[=:]\s*['\"][a-zA-Z0-9_\-]{16,}['\"]", "CRITICAL", "Secret Exposure"),
            ("Hardcoded Password", r"(?i)(?:password|passwd|db_password)\s*[=:]\s*['\"][^'\"\s]{8,}['\"]", "HIGH", "Credential Hardcoding"),
            ("Unsafe Shell Execution (shell=True)", r"subprocess\.[a-zA-Z_]+\([^)]*shell\s*=\s*True", "MEDIUM", "Command Injection Risk"),
            ("Dynamic Code Execution (eval)", r"(?<![\w.])eval\s*\(", "MEDIUM", "Code Injection Risk"),
        ]

        supported_exts = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".env", ".yml", ".yaml"}
        skip_dirs = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build"}

        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if d not in skip_dirs]

            for file in files:
                ext = os.path.splitext(file)[1]
                if ext in supported_exts:
                    file_path = os.path.join(root, file)
                    rel_path = os.path.relpath(file_path, repo_path).replace("\\", "/")

                    try:
                        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                            content = f.read()
                        for label, pattern, severity, finding_type in RULES:
                            for match in re.finditer(pattern, content):
                                line_no = content.count("\n", 0, match.start()) + 1
                                findings.append({
                                    "file": rel_path,
                                    "line": line_no,
                                    "type": finding_type,
                                    "vulnerability": label,
                                    "severity": severity,
                                })
                    except Exception:
                        continue

        return findings
