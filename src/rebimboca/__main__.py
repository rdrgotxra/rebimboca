"""Launch and initialize Rebimboca's interactive asyncio shell."""

# PYTHONSTARTUP has no module spec; python -m uses a spec to launch.
if __name__ == "__main__" and globals().get("__spec__") is None:
    import rebimboca as bim  # noqa: F401
    from rebimboca._scene import _set_title_namespace

    def _rebimboca_namespace():
        # The console namespace is separate from the __main__ module.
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
        """Replace this process with Python's native asyncio console."""
        import os
        import sys

        os.environ["PYTHONSTARTUP"] = os.path.abspath(__file__)
        os.execv(sys.executable, [sys.executable, "-q", "-m", "asyncio"])

    if __name__ == "__main__":
        main()
