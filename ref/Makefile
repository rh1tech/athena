# ref/athena: desktop runner; athena_core.c is the engine the RP2350
# firmware compiles too.
# -ffp-contract=off: no fused multiply-adds, so float results follow the
# source order: the golden test against PyTorch stays tight, and the board
# (built the same way) matches the Mac bit for bit.
CC ?= cc
CFLAGS ?= -O2 -std=c99 -Wall -Wextra -ffp-contract=off

athena: athena_cli.c athena_core.c athena_core.h
	$(CC) $(CFLAGS) -o $@ athena_cli.c athena_core.c -lm

clean:
	rm -f athena

.PHONY: clean
