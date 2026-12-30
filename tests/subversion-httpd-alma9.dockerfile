# check=skip=CopyIgnoredFile
# make est_9809

FROM almalinux:9.4
LABEL __copyright__="(C) Guido Draheim, licensed under the EUPL" \
      __version__="1.7.1516"

ARG PYTHON_EXE=/usr/libexec/platform-python
ENV PYTHON_EXE="${PYTHON_EXE}"
ENV SSL="--setopt sslverify=false"
ENV GPG="--nogpgcheck"
ARG TESTUSER=testuser
ARG TESTPASS=P@ssw0rd.390baab0b82d21f7a831476df0f632aa
EXPOSE 80

# recommended volumes (defaults are initialized here)
LABEL SVNREPOS="/srv/svn" SVNCONFIGS="/etc/subversion"  HTMLPAGES="/var/www/html"

COPY tmp/systemctl3.py /usr/bin/systemctl3.py
RUN sed -i -e "s|/usr/bin/env python.*|${PYTHON_EXE}|" /usr/bin/systemctl3.py

RUN cp /usr/bin/systemctl3.py /usr/bin/systemctl
RUN yum install $SSL $GPG -y httpd httpd-tools mod_dav_svn subversion
COPY tmp/systemctl3.py /usr/bin/systemctl
RUN cp /usr/bin/systemctl3.py /usr/bin/systemctl

RUN echo '<a href="/svn/testrepo">/svn/testrepo</a>' > /var/www/html/index.html

RUN mkdir -v /srv/svn \
    ; svnadmin create /srv/svn/testrepo \
    ; htpasswd -b -c /etc/subversion/passwd ${TESTUSER} ${TESTPASS} \
    ; chown -R apache:apache /srv/svn/testrepo
RUN { echo "RequestHeader edit Destination ^https http early" \
    ; echo "<Location /svn>" \
    ; echo "  DAV svn" \
    ; echo "  SVNParentPath /srv/svn" \
    ; echo "  AuthType Basic"  \
    ; echo '  AuthName "Subversion Repo"' \
    ; echo "  AuthUserFile /etc/subversion/passwd" \
    ; echo "  Require valid-user" \
    ; echo "</Location>" \
    ; } > /etc/httpd/conf.d/svn.conf

RUN systemctl enable httpd
CMD ["/usr/bin/systemctl"]
