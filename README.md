# nvim-jump

Pick up an unsaved Neovim draft on another machine, cursor and all.

```sh
# Start writing on your laptop
nvim-jump open ~/draft

# In another terminal, save a checkpoint every ten seconds
jump keep draft --source ~/draft \
  --via ~/.local/bin/nvim-jump --on server --every 10s
```

Leave a line half written. Once a checkpoint lands, the server can reopen that line even if the laptop is gone.

```sh
# On the server, after stopping or isolating the laptop
jump recover draft --into ~/recovered \
  --via ~/.local/bin/nvim-jump --take-over
nvim-jump open ~/recovered/app
```

## Install

Install [Jump](https://github.com/AVGVSTVS96/jump#install) and Neovim on the machines where you edit. A host that only stores checkpoints needs Jump alone. The helper is one executable with a POSIX shell launcher and Lua that runs in Neovim.

```sh
git clone https://github.com/AVGVSTVS96/nvim-jump
mkdir -p ~/.local/bin
install -m 755 nvim-jump/nvim-jump ~/.local/bin/nvim-jump
```

Put `~/.local/bin` on your PATH. Replace `server` with your SSH alias. For a local trial, omit `--on server` and use a fresh recovery directory on the same machine.

## What survives

`open` creates a private draft directory and starts a clean Neovim session. Each capture reads the text and byte position of the cursor together over the editor's local socket. The checkpoint contains a single JSON file. It covers one draft, including blank lines and trailing spaces. Your configuration, other buffers, undo history and editing mode stay behind.

- `:w` writes the draft locally. `:wq` saves and exits. Jump can capture unsaved edits while you type.
- `:q!` discards local edits. If you discard changes, capture pauses until you reopen the draft. Previously saved checkpoints remain available.
- Keep the draft active during capture. If you switch buffers or suspend Neovim, the periodic saver retries until you return.
- After a crash, recover into a new directory. The helper refuses to substitute an older local file for a missing editor. If you only have a local save, copy `scratch.json` into a new directory and open that directory with `nvim-jump open`.

Only completed checkpoints survive loss of the source. Check the latest with `jump status draft --on server`. For a planned move, exit with `:wq`, stop the periodic saver and run the same `keep` command once without `--every 10s`. Taking over blocks the old writer from publishing. It cannot close a disconnected editor. Follow Jump's printed command to keep saving the recovered draft.

## Development

This is an independent [Jump integration](https://github.com/AVGVSTVS96/jump/blob/main/docs/integrations.md). Run `python3 test.py` to exercise typing, capture, crash handling and recovery in disposable terminals. Set `JUMP_BIN` to the absolute path of a Jump executable to also test a takeover. The standalone tests use the Python standard library and Neovim. Tested on macOS with Neovim 0.12.2 and Linux with 0.12.6.

[MIT](LICENSE)
