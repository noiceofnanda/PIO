# Shared setup for the final checkpoint flow. Run its entry points in Bash.
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
: "${PIO_BUILD_ROOT:?Set PIO_BUILD_ROOT to the LibreLane project with the saved checkpoints}"
: "${PDK_ROOT:?Set PDK_ROOT to the Ciel PDK installation root}"
PIO_BUILD_ROOT=$(cd -- "$PIO_BUILD_ROOT" && pwd -P)
PDK_ROOT=$(cd -- "$PDK_ROOT" && pwd -P)
export PIO_BUILD_ROOT PDK_ROOT
PDK=ihp-sg13cmos5l
export PDK
librelane_python=${PIO_LIBRELANE_PYTHON:-python3}
config=${PIO_CONFIG:-$PIO_BUILD_ROOT/src/config_nor4_2.json}
pdk_revision=89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
pdk_version_root=$PDK_ROOT/ciel/ihp-sg13/versions/$pdk_revision
dest=${PIO_OUTPUT_DIR:-$PIO_BUILD_ROOT/runs/wire500-cap370-output}
mkdir -p -- "$dest"
dest=$(cd -- "$dest" && pwd -P)
if [[ "$dest" == "$project/artifacts" || "$dest" == "$project/artifacts/"* ]]; then
    echo 'Use a separate output directory to preserve the checked-in signoff evidence.' >&2
    exit 2
fi
cd -- "$PIO_BUILD_ROOT"
