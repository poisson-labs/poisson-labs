The names kept for a later release of the lab, and what each will do. `test_f2_tree.py` reads the reserved names from the first column: until a name works, no command takes it and no line prints it. `test_f2_chat.py` reads the stage column: the one row marked 2, `poisson` alone, is the one that works now.

| name | what it will do | stage |
|---|---|---|
| `poisson` alone | opens the terminal chat, starting the local server first if it is down | 2 |
| `poisson login`, `poisson logout` | sign in to Poisson Cloud and out | 7 |
| `poisson mcp --address URL` | reach a backend by address | 3 |
| `--yes` | reserved so that it is never given a meaning by accident: nothing in the lab starts a paid run on a flag | never |
