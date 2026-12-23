## README Mac OS

There is an on going effort to run Aakaar using dependencies from mac port. 
See issue [#161](https://gitlab.gnome.org/jpu/cambalache/-/issues/161)

In the mean time you can run Aakaar building a docker image and installing
a X server.

Steps:
 - Install [Docker](https://www.docker.com/) and [Xquarts](https://www.xquartz.org/)
 - Build aakaar docker image
   - `docker build -t aakaar .`
 - Make sure docker can connect to the server
   - `xhost +localhost`
 - Run docker image
   - `docker run -e DISPLAY=host.docker.internal:0 aakaar`
