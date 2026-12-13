#!/bin/zsh
set -e
workbench_dir="$(cd "$(dirname "$0")" && pwd -P)"
bundle_dir="$(cd "$workbench_dir/../.." && pwd -P)"
tuning_dir="${TC_TUNING_ROOT:-}"
if [[ -z "$tuning_dir" && "${bundle_dir:h:t}" == course-project && -d "${bundle_dir:h:h}/.local2" ]]; then
    tuning_dir="${bundle_dir:h:h}"
fi

python_exec="${TC_WORKBENCH_PYTHON:-}"
if [[ -z "$python_exec" ]]; then
    if [[ -x "$bundle_dir/.venv/bin/python" ]]; then
        python_exec="$bundle_dir/.venv/bin/python"
    elif [[ -n "$tuning_dir" && -x "$tuning_dir/.local2/venv/bin/python" ]]; then
        python_exec="$tuning_dir/.local2/venv/bin/python"
    else
        python_exec=python3.12
    fi
fi
if ! command -v "$python_exec" >/dev/null 2>&1; then
    print -u2 'Python 3.12를 설치하거나 TC_WORKBENCH_PYTHON에 실행 경로를 지정하세요.'
    exit 1
fi

args=( --port "${TC_WORKBENCH_PORT:-8878}" )
data_dir="${TC_WORKBENCH_DATA:-}"
if [[ -z "$data_dir" && -n "$tuning_dir" ]]; then
    data_dir="$tuning_dir/.local2/data/design-tc"
fi
if [[ -n "$data_dir" ]]; then args+=( --data "$data_dir" ); fi

model_dir="${TC_WORKBENCH_BASE:-}"
if [[ -z "$model_dir" && -f "$bundle_dir/fine-tuning/base/config.json" ]]; then
    model_dir="$bundle_dir/fine-tuning/base"
elif [[ -z "$model_dir" && -n "$tuning_dir" && -f "$tuning_dir/models/imajev-2b/base/config.json" ]]; then
    model_dir="$tuning_dir/models/imajev-2b/base"
fi
if [[ -n "$model_dir" ]]; then args+=( --base "$model_dir" ); fi

exec "$python_exec" -B "$workbench_dir/server.py" "${args[@]}"
