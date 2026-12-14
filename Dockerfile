# Live demo image for InterSystems Developer Cloud (one container, no web gateway needed:
# the SCO image has its own web server on port 52773). Local use stays scripts/install.sh.
FROM containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3

USER root
COPY . /opt/basketguard
COPY cloud/httpd-local.conf /usr/irissys/httpd/conf/httpd-local.conf
RUN rm -rf /opt/basketguard/.iris-data /opt/basketguard/.git \
    && chown -R irisowner:irisowner /opt/basketguard /usr/irissys/httpd/conf/httpd-local.conf
USER irisowner

RUN /opt/basketguard/cloud/build.sh

EXPOSE 52773
