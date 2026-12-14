Name:           clickflow
Version:        6.3.0
Release:        1%{?dist}
Summary:        Local desktop mouse and keyboard automation
License:        MIT AND LGPL-2.1-or-later
URL:            https://github.com/27kiki/ClickFlow
Source0:        clickflow-%{version}.tar.gz
BuildArch:      noarch
Requires:       python3 >= 3.10
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk3
Requires:       librsvg2
Requires:       adwaita-icon-theme
Recommends:     xdg-desktop-portal

%description
Build editable pointer and keyboard routines with a local GTK application.
The portable executable includes Python-Xlib and six.

%prep
%setup -q

%install
install -Dm755 clickflow %{buildroot}%{_bindir}/clickflow
install -Dm644 app.clickflow.ClickFlow.desktop %{buildroot}%{_datadir}/applications/app.clickflow.ClickFlow.desktop
install -Dm644 app.clickflow.ClickFlow.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/app.clickflow.ClickFlow.svg

%files
%license LICENSE THIRD-PARTY.md
%doc README.md
%{_bindir}/clickflow
%{_datadir}/applications/app.clickflow.ClickFlow.desktop
%{_datadir}/icons/hicolor/scalable/apps/app.clickflow.ClickFlow.svg
