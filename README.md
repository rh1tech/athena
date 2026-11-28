# Athena (Афина)

A small language model that answers questions and tells stories on an
RP2350 microcontroller board. It comes in two languages, English and
Russian (Афина). You chat with it on a green-phosphor terminal over HDMI,
using a USB keyboard. The model lives on the microSD card, so nothing else
is needed.

| | |
|---|---|
| model | mixture of experts, Llama-style: D 320, 10 layers, 10 heads / 2 KV heads, 8 experts (top 2) of SwiGLU 384, RoPE, context 512 |
| size | 33.3 M parameters stored, 11 M active per token; int4 weights (group 32, fp16 scales), int8 activations |
| files | `ATHENA2.BIN` 3.6 MB (dense part, loaded into PSRAM) + `EXPERTS.BIN` 16.6 MB (into PSRAM as far as it fits, the rest into flash) |
| tokenizer | SentencePiece BPE 4096, byte fallback, digits split; one per language |
| boards | FRANK M2 (Murmulator 2.0 pinout), Waveshare RP2350-PiZero (Z0); FRANK Next builds from source |

## Quick start

1. Download from the [latest release](https://github.com/rh1tech/athena/releases/latest):
   - the firmware for your board:
     - `m2_athena_1_00.uf2` for FRANK M2;
     - `z0_athena_1_00.uf2` for the RP2350-PiZero;
     - the `-ru` images show the boot log in Russian. After loading, the interface follows the model's language;
   - one model pack: `athena-model-en_1_00.zip` (English) or `athena-model-ru_1_00.zip` (Russian).
2. Unzip the model pack to the root of a FAT32 or exFAT microSD card. That gives `/athena/ATHENA2.BIN` and `/athena/EXPERTS.BIN`.
3. Hold BOOTSEL, plug the board in, and copy the `.uf2` file onto the drive that appears.
4. Connect HDMI and a USB keyboard:
   - on the M2, the keyboard goes into the native USB port;
   - on the PiZero, it goes into the PIO-USB socket. The PiZero shows 16 colours, and its scanlines are off.
5. On the first start, the experts that do not fit in PSRAM are written to flash. This takes about 3 minutes and happens only once per model.

Keys:
- **Enter:** ask
- **Up:** repeat the last question
- **Esc:** stop the answer
- **F1:** help
- **F2:** clear the screen
- **F3:** creativity 0–9 (0 always gives the surest answer)
- **F4:** phosphor colour (green, amber or white)
- **F5:** Russian (ЙЦУКЕН) or Latin layout

## Results

Both models are int4 exports, scored by `train/eval.py`:

- **Russian, round 6 (release):** 97% (64/66) greedy on `train/basic_ru3.jsonl`, 96% at the default creativity. That set was written before round 4 and was never used to design the training data. On the frozen eval sets, which the release round also teaches:
  - wordings: 96.6%;
  - sums, numbers, letters: 98.7%;
  - "I don't know" for made-up names: 98.0%;
  - people, places and works: 98.3%;
  - FRANK boards and firmware: 91.4%.
- **English, round 5 (release), on 21 K held-out questions:**
  - question wordings never trained on: 78.4%;
  - trained wordings: 97.3%;
  - sums, numbers, letters: 99.0%;
  - "I don't know" for made-up names: 98.4%.

On the board, the logits are bit-identical to the Mac runner `ref/athena` (`golden` command). Speed is about 3.5 tokens/s on the M2 and the PiZero at 504 MHz, and the first token arrives after 2–4 s.

Weak spots:
- the stories can wander off their topic;
- "why" questions;
- facts the model has only read as prose and never been asked about.

## Training data

**Russian (Афина)**
- **Books:** public-domain Russian books written in Russian. A book qualifies when every author died in 1955 or earlier (1951 for authors who served in the Second World War), it is not a translation, and its author is not on a list of authors rehabilitated after their death. That leaves about 19 K books. The simplest prose is selected first, children's books always (`data/books_ru.py`).
- **Russian Wikipedia:** the articles that also exist in Simple English Wikipedia (`data/gen_wiki_ru.py`).
- **Wikidata facts with Russian labels,** from the QLever endpoint (`data/fetch_ru_labels.py`).
- **Hand-written tables** in `data/facts/curated_ru/`.
- **Questions and answers** from all of the above, with case forms from pymorphy3 (`data/ru_morph.py`, `data/gen_qa_ru.py`, `data/gen_kb_ru.py`, `data/gen_wikiqa_ru.py`, `data/gen_extra_ru.py`).
- **The FRANK site's Russian pages** (`data/extract_frank.py --lang ru`).

**English:** children's stories, Simple English Wikipedia, an encyclopedia written from `data/facts`, and the same kinds of generated questions (`data/gen_qa.py`, `data/gen_corpus.py`).

Eval questions are held out per relation and per wording, so the scores measure questions the model has not seen. A release round (`--release`) also teaches the held-out facts, while leaving the eval files byte-identical.

## Pipeline

Data runs on a CPU server and training on a Mac (MPS):

    python3 tokenizer/train_tok.py ...         # SentencePiece, per language
    python3 data/prepare.py pretrain ...       # tokenised shards
    python3 train/train.py --run pre_ru --preset athena2 --data data/shards/pre_ru ...
    python3 data/gen_qa_ru.py --release ...    # the chat set
    python3 data/prepare.py sft ...
    python3 train/train.py --run sft_ru --preset athena2 --init-from out/pre_ru/ckpt.pt --qat-from-frac 0.5 ...

Then export, check and evaluate:

    python3 train/export.py out/sft_ru.pt out/ATHENA2.BIN --experts out/EXPERTS.BIN --tokenizer tokenizer/athena_ru.model
    make -C ref && python3 train/golden.py out/sft_ru.pt --bin out/ATHENA2.BIN --experts out/EXPERTS.BIN --exe ref/athena
    python3 train/eval.py out/sft_ru.pt --qat --prefix --eval out/eval_ru/eval.jsonl
    python3 train/basic_check.py ...
    ref/athena out/ATHENA2.BIN --experts out/EXPERTS.BIN --chat

`tools/budget.py` gives the size and speed for any configuration. Datasets,
shards, checkpoints and the model files are not in git; the model files
are in the releases.

## Firmware (`firmware/`)

The firmware is built on [frank-sdk](https://github.com/rh1tech/frank-sdk) (a git submodule), which provides:
- board bring-up: clocks, PSRAM, the console, reboots and the watchdog;
- HDMI: 640x480 in 256 colours over HSTX, or 16 colours over PIO on the PiZero;
- the microSD card and FatFs;
- the USB or PS/2 keyboard.

How it works:
- **Engine:** the same `ref/athena_core.c` as on the Mac.
- **Matrix-vector product** (`src/matvec.c`): int4 weights × int8 activations with the M33's `SMLAD`, split across both cores. The integer sums are exact.
- **Terminal** (`src/term.c`): an 8-bit 640x480 frame with 8x16 CP866 glyphs (Terminus Cyrillic) and a phosphor glow. The palette has 16 steps, and on HSTX boards a dimmer palette on odd lines draws scanlines. UTF-8 text is drawn in CP866.

Building and flashing:

    git submodule update --init
    cd firmware
    ./build.sh M2              # development build: USB CDC console, PS/2 keyboard
    ./build.sh M2 release      # USB keyboard on the native port, console on the UART
    ./build.sh Z0 [ru]         # PiZero: console on native USB, keyboard on PIO-USB
    ./build.sh NA              # FRANK Next
    ./release.sh 1.00          # every release image and the model packs, into release/
    tools/flash.sh build-m2    # "~BOOT~" over the console, then picotool load

The console speaks frank-sdk's protocol: `~C name args~`, answered with
`OK name`. `tools/console.py` wraps it:

    tools/console.py put ../out/ATHENA2.BIN /athena/ATHENA2.BIN    # onto the microSD, CRC-checked
    tools/console.py cmd load
    tools/console.py ask "Какая столица Франции?"
    tools/console.py cmd "golden 1,4,325,316"                      # compare with ref/athena --tokens

Commands: `stat`, `type`, `key`, `golden`, `bw`, `mv`, `vid`, `addr`, `xs`,
`put`, `load`, `rm`, `experts`, `scheme`, `creat`, `reboot`, plus
frank-sdk's own (`~C help~` lists them).

## History

- **Athena 1:** English only, a dense 7 M-parameter model (D 256, 8 layers) in one 5.1 MB `ATHENA.BIN`.
- **Athena 2:** the mixture of experts above. It has three times the parameters at about the same cost per token, and the experts that do not fit in PSRAM are read from flash.
- **Афина:** the same model trained from scratch in Russian on public-domain books, with Cyrillic display and keyboard input in the firmware.
- **1.00:** the first public release, for the FRANK M2 and the RP2350-PiZero.

## Contributing

Install the hooks once per clone:

    tools/install-hooks.sh

They refuse any commit whose message or identity credits an AI tool
(`tools/check-attribution.sh`). The same check runs on GitHub for every
push and pull request.

## Author

Mikhail Matveev, [rh1.tech](https://rh1.tech), xtreme@rh1.tech

## Licence

GPL-3.0-or-later. The training and export code follows the structure of
Karpathy's llama2.c (MIT). Font: Terminus (SIL OFL 1.1,
`firmware/src/LICENSE.terminus`).

Data:
- Wikidata (CC0);
- Wikipedia (CC BY-SA);
- mledoze/countries (ODbL);
- Periodic-Table-JSON (CC BY-SA);
- the public-domain books;
- TinyStories (CDLA-Sharing-1.0), used for the English model's stories and machine-translated for the Russian one.
