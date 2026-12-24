# Installation

You need two machines: one with internet access to prepare the bundle, and the server.

## The server

- Ubuntu Server 24.04, 64-bit x86. Other Linux systems with Docker Engine 27 or newer and
  Compose 2.30 or newer should work but have not been tested.
- Without a GPU, use only small models, for trying things out. For real use, plan an NVIDIA GPU
  with enough memory for the model file plus its context.
- Memory: 16 GB for the services, plus what the chat model needs. Reading documents alone may
  use 8 GB (`PARSER_MEMORY_GB`), and making Office files 4 GB (`CONVERTER_MEMORY_GB`).
- Free disk space: 40 GB, plus the chat model twice (the file, and the copy inside Ollama), plus
  about three times the size of the documents that people will upload.

## 1. Prepare the bundle on the connected machine

You need Docker and a copy of this repository.

```sh
scripts/build-bundle.sh                 # makes bundle/dmdegpt-0.5.0.tar
scripts/download-search-models.sh       # two small models for searching in documents, 1.3 GB
scripts/download-host-packages.sh       # only if the server does not have Docker yet
```

Behind a proxy that inspects HTTPS, set `BUILD_CA=/path/to/authority.crt` first.

Download the chat model as a GGUF file from a source you trust, and note its published SHA-256.
Copy the bundle, its `.sha256` file, the packages and the models to the server on approved media.

## 2. Install Docker, if it is missing

```sh
sudo apt-get install ./host-packages/*.deb
```

For NVIDIA GPUs, also install the driver and the NVIDIA Container Toolkit from their offline
packages, then run `sudo nvidia-ctk runtime configure --runtime=docker` and restart Docker. This
step has not been tested by us yet, because our test machine has no GPU.

## 3. Install DMDEGPT

```sh
sha256sum --check dmdegpt-0.5.0.tar.sha256
sudo tar -xf dmdegpt-0.5.0.tar -C /opt
cd /opt/dmdegpt-0.5.0
sudo ./install.sh --hostname dmdegpt.example.lan --admin yourname
```

`--hostname` is the name or IP address that people type in the browser. The script checks every
file, loads the images, generates passwords and a certificate, starts the services, waits until
they are healthy, and asks for the administrator's password.

It is safe to run again. Settings, passwords and data that exist are kept.

**Certificate.** The script makes its own authority. Install `certs/ca.crt` as a trusted
authority on people's computers, or replace `certs/server.crt` and `certs/server.key` with a
certificate from your organization and run `sudo docker compose restart nginx`. The key must be
readable by user 101.

## 4. Add a chat model

```sh
sha256sum /media/usb/model.gguf        # compare with the published value
sudo cp /media/usb/model.gguf models/
sudo ./import-model.sh models/model.gguf my-model --display-name "My model" --context 16384
```

If the model can reason, add the engine's setting for each level. Examples:

- on or off: `--reasoning '{"fast": false, "balanced": true, "deep": true, "maximum": true}'`
- levels: `--reasoning '{"fast": "low", "balanced": "medium", "deep": "high", "maximum": "high"}'`

You can change all of this later under Administration, Models.

## 5. Turn on search in documents

Two more models find passages in documents: one places texts by meaning (embedding), the other puts
the passages found in order (reranking). They run in their own service, `inference`, also when your
chat models are on another server.

```sh
sudo cp /media/usb/Qwen3-Embedding-0.6B-Q8_0.gguf /media/usb/qwen3-reranker-0.6b-q8_0.gguf models/
sudo ./import-model.sh models/Qwen3-Embedding-0.6B-Q8_0.gguf qwen3-embedding --role embedding \
  --display-name "Qwen3 Embedding 0.6B" \
  --query-prefix 'Instruct: Given a question, find passages that answer it\nQuery: '
sudo ./import-model.sh models/qwen3-reranker-0.6b-q8_0.gguf qwen3-reranker --role reranking \
  --display-name "Qwen3 Reranker 0.6B"
```

Without the second model the search works, but it cannot leave out passages that do not fit.

The search models use the processor. On our test machine with four cores and no GPU, a search took
about 15 seconds with the default settings, nearly all of it for the second model. More cores
shorten this. Under Administration, Knowledge, "Passages found by a search" at 10 instead of 24
made it about 7 seconds, and still found the right page first for all of our test questions.

**Scanned pages.** `DMDEGPT_OCR_LANGUAGES` in `.env` names the languages to recognize, such as
`eng,deu,fra`. The image contains 125 languages. Run `sudo ./install.sh` after a change. It applies
to files added from then on.

## 6. Check that nothing can reach the internet

```sh
sudo ./verify-offline.sh
```

Every container tries to open connections to public addresses, and the script fails if one
succeeds. Run it while the server still has a connection, if it ever has one: that is when the
result means most.

## A sandbox for the scripts of skills

Optional. Some skills bring small Python or shell scripts. They run only on a machine of their own, so
that a script that breaks out of its container finds nothing there. Without it such scripts are
refused, and everything else works.

You need a second machine, for example a small virtual machine: 64-bit x86, 2 processor cores, 4 GB of
memory, 10 GB of disk, Docker as above, and nothing else on it.

1. On the connected machine, after `scripts/build-bundle.sh`, run `scripts/build-sandbox-bundle.sh`. It
   needs `dpkg-deb`. Copy `bundle/dmdegpt-sandbox-0.5.0.tar` to the sandbox machine.
2. On the sandbox machine, with its own address:

   ```sh
   sudo tar -xf dmdegpt-sandbox-0.5.0.tar -C /opt
   sudo /opt/dmdegpt-sandbox-0.5.0/install.sh --address 192.168.1.60
   ```

   This installs gVisor from the bundle, which stands between the scripts and the kernel, and makes a
   certificate and a password.
3. Copy the two files `sandbox_token` and `sandbox_certificate` from its directory `access` to the
   directory `secrets` of DMDEGPT, and run there:

   ```sh
   sudo ./install.sh --sandbox 192.168.1.60
   ```

   The installer runs a test script. Administration, Agents shows the state of the sandbox.
4. In the firewall of the sandbox machine, accept port 8443 from the DMDEGPT server only, and forbid
   the machine to open connections to your network.

Every script gets a new container without a network, rights or write access outside of its memory, for
at most 60 seconds, 512 MB of memory and 64 processes. `.env` on the sandbox machine changes these
limits. If you raise the time, raise `DMDEGPT_SANDBOX_TIMEOUT_SECONDS` in the `.env` of DMDEGPT too.

Install new sandbox bundles soon: they bring the security fixes of gVisor.

## Malware scanning

Optional. Files are then checked with ClamAV before anything reads them, and wait if the scanner is
not running.

1. Build the bundle with `scripts/build-bundle.sh --with-image clamav/clamav:stable`.
2. On a connected machine, download the signatures:

   ```sh
   mkdir clamav && docker run --rm -v "$PWD/clamav:/var/lib/clamav" clamav/clamav:stable freshclam
   ```

   Copy the `clamav` directory into the installation directory. Repeat this as often as you can:
   old signatures miss new malware. ClamAV notices new files by itself.
3. Append `:compose.clamav.yaml` to `COMPOSE_FILE` in `.env` and run `sudo ./install.sh`. ClamAV
   needs up to 2 GB of memory, and a minute to start.

## Using an Ollama server you already have

1. On the Ollama server, let it accept connections from other machines. By default it answers only
   itself.
   - Linux: run `sudo systemctl edit ollama`, add the two lines below, then run
     `sudo systemctl restart ollama`.

     ```
     [Service]
     Environment="OLLAMA_HOST=0.0.0.0:11434"
     ```
   - Windows: set the environment variable `OLLAMA_HOST` to `0.0.0.0:11434`, then quit Ollama
     and start it again.

   Ollama has no password and the connection is not encrypted. Allow port 11434 in its firewall
   only from the DMDEGPT server.
2. On the DMDEGPT server, run the installer with that address. Everything else is kept.

   ```sh
   sudo ./install.sh --hostname dmdegpt.example.lan --remote-ollama 192.168.1.50
   ```
3. Open Administration, Models. The models on that server are listed under "Installed but not
   registered". Choose Register for each one people should use, then make one the default.

Entering the server's address under "Add server" is not enough: DMDEGPT's services have no route to
your network, so a small forwarder, `remote-ollama`, passes connections to this one address. One
such server is supported. To change its address, run the same command again.

"Answers at the same time" should match `OLLAMA_NUM_PARALLEL` on the Ollama server. With several
models, `OLLAMA_MAX_LOADED_MODELS` there decides how many stay in memory at once. If only one does,
switching between models makes people wait while it loads.

## Using vLLM

The adapter is tested against vLLM's documented format, not yet against a running vLLM server.

1. Build the bundle with the image: `scripts/build-bundle.sh --with-image vllm/vllm-openai:TAG`.
   Choose a tag that supports your model.
2. Copy the model's directory (safetensors format) to `models/`.
3. Add to `.env`: `VLLM_IMAGE`, `VLLM_MODEL_DIR` (the directory's name) and `VLLM_MODEL_NAME`,
   and append `:compose.vllm.yaml` to `COMPOSE_FILE`.
4. Run `sudo ./install.sh`, then add the server `http://vllm:8000` under Administration, Models,
   and register the model. Set "Answers at the same time" much higher than for Ollama, for
   example 32. Measure with your own hardware before promising a number of users.
