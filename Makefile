.SUFFIXES:
.DEFAULT_GOAL := all
TARGET := clock.blend
SUBDIRS := utils/constants parts

all: $(TARGET)

include $(SUBDIRS:%=%/Makefile)

%.stl: %.scad $(CURDIR)/utils/constants/constants.scad
	@echo Generating $(basename $(notdir $@))
	@openscad --hardwarnings -o $@ --export-format binstl -d $(basename $@).deps $<

.PHONY: clean
clean:
	@find parts -type f -name '*.stl' -delete
	@find parts -type f -name '*.deps' -delete
	@find parts -type f -name '*.pyc' -delete
	@find $(CURDIR)/utils/constants -type f -name "*scad" -delete
	@rm --force clock.blend


.PHONY: detect_collisions
detect_collisions: $(CURDIR)/utils/detect_collisions.py
	python3 $<

.PHONY: check_assembly
check_assembly: $(STL_FILES) $(PY_FILES) assembly.py
	python3 assembly.py --check

clock.blend: detect_collisions check_assembly assembly.py $(STL_FILES) $(PY_FILES)
	@rm --force $@
	blender --background --python-exit-code 1 --python assembly.py -- --blend $@


rwildcard=$(foreach d,$(wildcard $(1:=/*)),$(call rwildcard,$d,$2) $(filter $(subst *,%,$2),$d))
ALL_STL_DEPS := $(call rwildcard,parts,*.deps)
-include $(ALL_STL_DEPS)
