# Changed by the Aakaar developers, 2026
FILES=\
    data/io.github.nityam_vasu.Aakaar.metainfo.xml.in \
    data/io.github.nityam_vasu.Aakaar.desktop.in \
    $(NULL)

PYTHON_FILES=$(shell find ../aakaar/ -name "*.py")
UI_FILES=$(shell find ../aakaar/ -name "*.ui")


aakaar.pot: POTFILES ../_build/.ninja_log
	meson compile -C ../_build/ aakaar-update-po

POTFILES: ${PYTHON_FILES} ${UI_FILES}
	@ echo Generating $@
	@ python3 filter_translatable.py ${FILES} ${PYTHON_FILES} ${UI_FILES} > $@

../_build/.ninja_log:
	cd .. && meson setup --wipe --prefix=~/.local _build .

.PHONY: clean

clean:
	rm -f POTFILES
