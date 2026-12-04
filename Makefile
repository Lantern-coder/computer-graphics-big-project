# 快捷命令（macOS / Linux；Windows 用 scripts/dev.ps1）
.PHONY: install verify run serve web test lint eval handcalc clean

install:
	pip install -r requirements.txt
	pip install -e . --no-deps

verify:
	python scripts/verify_env.py

run:
	python -m structgen run "做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌"

serve:
	@test -f web/dist/index.html || (cd web && npm install && npm run build)
	python -m structgen serve --reload

web:
	cd web && npm install && npm run dev

test:
	pytest -m "not geom" -q

test-geom:
	pytest -m geom -q

lint:
	ruff check src tests scripts eval

handcalc:
	python -m structgen handcalc

eval:
	python eval/run_eval.py

clean:
	rm -rf runs/* .pytest_cache .ruff_cache
