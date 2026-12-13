# Build environment: the pspdev toolchain (GNU binutils with the PSP's Allegrex
# CPU and VFPU instructions) plus Python for the build scripts.
#   docker build -t pursuitforce-decomp .
#   docker run --rm -v "$PWD:/src" -w /src pursuitforce-decomp make TOOLCHAIN=psp
FROM pspdev/pspdev:latest
RUN apk add --no-cache python3
