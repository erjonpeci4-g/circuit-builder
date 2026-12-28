# Everyday simulator image: ngspice from Debian, Xyce from the HDL Containers project (GPLv3 build, pinned by digest).
FROM hdlc/xyce@sha256:ca148612d8d9b8bebd3d3c165380c9036000f2fdfd2c4e91dd55e9573aa135ff AS xyce
RUN mkdir /opt/xyce && cp -a /usr/local/bin/Xyce /opt/xyce/ && mkdir /opt/xyce/lib && \
    ldd /usr/local/bin/Xyce | awk '$3 ~ /^\// {print $3}' | grep -vE '/(libc|libm|libdl|libpthread|libstdc\+\+|libgcc_s)\.so' | xargs -I{} cp -L {} /opt/xyce/lib/

FROM debian:trixie-slim
RUN apt-get -o Acquire::ForceIPv4=true update && \
    apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends ngspice python3 python3-numpy libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=xyce /opt/xyce /opt/xyce
RUN printf '#!/bin/sh\nLD_LIBRARY_PATH=/opt/xyce/lib exec /opt/xyce/Xyce "$@"\n' > /usr/local/bin/Xyce && chmod +x /usr/local/bin/Xyce && Xyce -v && ngspice --version | head -3
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
