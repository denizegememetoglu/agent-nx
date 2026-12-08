#!/usr/bin/env python3
import multiprocessing
multiprocessing.set_start_method("fork", force=True)

from nxbt.cli import main

if __name__ == "__main__":
    main()
