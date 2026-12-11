# What the frozen app runs. PyInstaller needs a script rather than a
# module path; everything it does is in fabula.app.
from fabula.app import main

if __name__ == "__main__":
    main()
