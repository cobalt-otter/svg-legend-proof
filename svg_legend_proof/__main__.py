from .cli import main, prepare_terminal

if __name__ == "__main__":
    prepare_terminal()
    raise SystemExit(main())
