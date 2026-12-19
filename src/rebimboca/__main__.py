"""Start Python's asyncio shell with Rebimboca ready to use."""

import os
import subprocess
import sys


# [Estudo] O console asyncio mantém a interação do Python e o desenho
# [Estudo] das janelas ativos enquanto você digita comandos.
def main():
    """Run the native console so GLFW can draw between commands."""
    os.environ["PYTHONSTARTUP"] = os.path.abspath(__file__)
    command = [sys.executable, "-q", "-m", "asyncio"]
    if sys.platform == "win32":
        # Windows os.execv spawns a detached process and exits this one.
        raise SystemExit(subprocess.call(command))
    os.execv(sys.executable, command)


# [Estudo] Ao executar o pacote iniciamos o console. Quando o console
# [Estudo] relê este arquivo como inicialização, importamos bim e os
# [Estudo] presets.
if __name__ == "__main__":
    if __spec__ is None:  # Executed as PYTHONSTARTUP inside the console.
        import rebimboca as bim  # noqa: F401
        from rebimboca import ghost, hidden, styles, visible  # noqa: F401
    else:
        main()
