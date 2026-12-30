#! /usr/bin/bash

configdir="${CONFIGDIR:-/etc}"
datadir="${DATADIR:-/srv}"
svnrepos="${SVNREPOS:-$datadir/svn}"
svnconfigs="${SVNCONFIGS:-$configdir/subversion}"
passwd="${svnconfigs}/passwd"
tmpdir="${TMPDIR:-/tmp}"
genconfigs="${tmpdir}/subversion"
svnauthname="${SVNAUTHNAME:-Subversion Repo}"

set -xe

test -d "${datadir}" || mkdir -v "${datadir}"
test -d "${tmpdir}" || mkdir -v "${tmpdir}"
test -d "${configdir}" || mkdir -v "${configdir}"
test -d "${genconfigs}" || mkdir -v "${genconfigs}"
test -d "${svnconfigs}" || mkdir -v "${svnconfigs}"
test -d "${svnrepos}" || mkdir -v "${svnrepos}"

test -f "${passwd}" || touch "${passwd}"

[ -d "$svnrepos" ] || exit 0
ls "$svnrepos" | wc -l

echo "<h2>$authname</h2>" > ${genconfigs}/index.html

for repo in $(ls "$svnrepos"); do
   svnrepo="$svnrepos/$repo"
   if [ -f "$svnrepo/format" ]; then
      if [ -f "${svnconfigs}/$repo.groups" ]; then
         groups="${svnconfigs}/$repo.groups"
      else
         echo "committers: admin" > "${genconfigs}/svn-$repo.groups"
         users=(); while IFS=: read -r user pass; do users=("${users[@]}" "$user"); done < $passwd
         echo "readers: ${users[*]}" >> "${genconfigs}/svn-$repo.groups"
         groups="${genconfigs}/svn-$repo.groups"
      fi
      
      {
      echo "# generated from $0"
      echo  "<Location \"/svn/$repo\">"
      echo "   DAV svn"
      echo "   SVNPath $svnrepo"
      echo ""
      echo "   <Limit GET PROPFIND OPTIONS REPORT>"
      echo "      AuthType Basic"
      echo "      AuthName \"$svnauthname\""
      echo "      AuthUserFile $passwd"
      echo "      AuthGroupFile $groups"
      echo "      Require group readers committers"
      echo "   </Limit>"
      echo "   <LimitExcept GET PROPFIND OPTIONS REPORT>"
      echo "      AuthType Basic"
      echo "      AuthName \"$svnauthname\""
      echo "      AuthUserFile $passwd"
      echo "      AuthGroupFile $groups"
      echo "      Require group committers"
      echo "   </LimitExcept>"
      echo "</Location>"
      } > ${genconfigs}/svn-$repo.conf
      echo "<li><a href=\"/svn/$repo\">/svn/repo</a></li>" >> ${genconfigs}/index.html
  fi
done
