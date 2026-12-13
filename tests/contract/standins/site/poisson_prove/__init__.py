"""A stand-in for the `poisson_prove` package: only its documented reader, `store.Store.read`.

It is put first on the import path by the lab's contract-test loader and by the server's own
tests, in place of Prove. It reads the stand-in command's store (`standins/prove_cli.py`).
"""

STAND_IN = True
__version__ = "0.5.0+standin"
