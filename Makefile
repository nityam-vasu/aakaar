SDK_VERSION=51

cambalache.flatpak: repo
	flatpak build-bundle repo $@ io.github.nityam_vasu.Aakaar

repo: io.github.nityam_vasu.Aakaar.json .git/objects
	flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
	flatpak install --noninteractive --user flathub org.gnome.Sdk//${SDK_VERSION}
	flatpak install --noninteractive --user flathub org.gnome.Platform//${SDK_VERSION}
	flatpak-builder --force-clean --repo=repo build io.github.nityam_vasu.Aakaar.json


cambalache_arm.flatpak: repo_arm
	flatpak build-bundle --arch=aarch64 repo $@ io.github.nityam_vasu.Aakaar

repo_arm: io.github.nityam_vasu.Aakaar.json .git/objects
	flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
	flatpak install --noninteractive --user flathub org.gnome.Sdk/aarch64/${SDK_VERSION}
	flatpak install --noninteractive --user flathub org.gnome.Platform/aarch64/${SDK_VERSION}
	flatpak-builder --arch=aarch64 --force-clean --repo=repo build io.github.nityam_vasu.Aakaar.json


.PHONY: install clean veryclean

install: cambalache.flatpak
	flatpak install --user cambalache.flatpak

clean:
	rm -rf repo cambalache.flatpak

veryclean: clean
	rm -rf .flatpak-builder
