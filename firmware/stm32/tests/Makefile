# Host unit tests for hardware-independent firmware modules.
CC ?= cc
CFLAGS = -std=c11 -O2 -Wall -Wextra -Wno-unused-parameter -I.. -I../../common
SRC = test_host.c ../radar/adf4351.c ../radar/dsp.c ../radar/freqplan.c ../nav/ubx.c ../nav/ekf.c

test_host: $(SRC)
	$(CC) $(CFLAGS) -o $@ $(SRC) -lm

run: test_host
	./test_host

clean:
	rm -f test_host
