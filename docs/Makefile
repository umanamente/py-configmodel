SPHINXOPTS ?= -W --keep-going
SPHINXBUILD ?= sphinx-build

.PHONY: help Makefile
help:
	@$(SPHINXBUILD) -M help . _build $(SPHINXOPTS) $(O)

%: Makefile
	@$(SPHINXBUILD) -M $@ . _build $(SPHINXOPTS) $(O)
