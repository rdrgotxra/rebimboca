# Unlike python -m, PYTHONSTARTUP runs without a module spec.
if __name__ == "__main__" and globals().get("__spec__") is None:
    # PYTHONSTARTUP exposes this alias in the interactive namespace.
    import rebimboca as bim  # noqa: F401
    from rebimboca._scene import _set_title_namespace

    def _rebimboca_namespace():
        return globals()

    _set_title_namespace(_rebimboca_namespace)
    del _set_title_namespace

    print(
        "\n"
        "████  █████ ████  █████ █   █ ████   ███   ███   ███\n"
        "█   █ █     █   █   █   ██ ██ █   █ █   █ █   █ █   █\n"
        "████  ████  ████    █   █ █ █ ████  █   █ █     █████\n"
        "█  █  █     █   █   █   █   █ █   █ █   █ █   █ █   █\n"
        "█   █ █████ ████  █████ █   █ ████   ███   ███  █   █\n"
        "\nProgrammable architecture\n"
    )
else:

    def main():
        import os
        import sys

        os.environ["PYTHONSTARTUP"] = os.path.abspath(__file__)
        os.execv(sys.executable, [sys.executable, "-q", "-m", "asyncio"])

    if __name__ == "__main__":
        main()
