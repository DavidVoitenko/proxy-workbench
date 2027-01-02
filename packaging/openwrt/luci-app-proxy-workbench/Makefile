include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-proxy-workbench
PKG_VERSION?=4.7.0
PKG_RELEASE:=1
PKG_LICENSE:=AGPL-3.0-only
PKG_MAINTAINER:=Proxy Workbench

# The feed of LuCI brings po2lmo, the tool for the translations.
PKG_BUILD_DEPENDS:=luci-base/host

PKGARCH:=all
LUCI_TITLE:=LuCI support for Proxy Workbench one-button VPN
# luci-base brings rpcd-mod-ucode and the fs/uci modules, firewall4 brings nftables-json.
LUCI_DEPENDS:=+luci-base +uci +uclient-fetch +ca-bundle +openssl-util +firewall4 +procd +ip-full

include $(INCLUDE_DIR)/package.mk

define Package/luci-app-proxy-workbench
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  TITLE:=$(LUCI_TITLE)
  PKGARCH:=all
  DEPENDS:=$(LUCI_DEPENDS)
endef

define Package/luci-app-proxy-workbench/description
  One-button VPN LuCI page using verified server lists with sing-box or mihomo
  from OpenWrt feeds and isolated fw4/nftables drop protection. Disabled by
  default; restores firewall and routing rules on disconnect or removal.
endef

define Package/luci-app-proxy-workbench/conffiles
/etc/config/proxy_workbench_vpn
/etc/proxy-workbench-vpn/own-server
/etc/proxy-workbench-vpn/about.json
endef

# rpcd reads the methods of the page only at its start.
define Package/luci-app-proxy-workbench/postinst
#!/bin/sh
[ -z "$$IPKG_INSTROOT" ] || exit 0
rm -f /tmp/luci-indexcache*
if [ -x /etc/init.d/rpcd ]; then
	/etc/init.d/rpcd reload >/dev/null 2>&1 || true
fi
# An update keeps the old place in the start order. 4.6.0-r1 started after the network.
if [ -e /etc/rc.d/S96proxy-workbench-vpn ]; then
	/etc/init.d/proxy-workbench-vpn enable
fi
# apk puts the new files in while the service runs, so a VPN that is on starts anew. The protection holds meanwhile.
if [ "$$PKG_UPGRADE" = "1" ] && [ "$$(uci -q get proxy_workbench_vpn.main.enabled)" = "1" ]; then
	/etc/init.d/proxy-workbench-vpn restart >/dev/null 2>&1 || true
fi
exit 0
endef

define Package/luci-app-proxy-workbench/prerm
#!/bin/sh
[ -z "$$IPKG_INSTROOT" ] || exit 0
# opkg keeps changed settings. A VPN that was on must not start by itself after a later installation.
if [ "$$PKG_UPGRADE" != "1" ] && [ "$$(uci -q get proxy_workbench_vpn.main.enabled)" = "1" ]; then
	uci set proxy_workbench_vpn.main.enabled=0
	uci commit proxy_workbench_vpn
fi
# default_prerm disables and stops the init script after this hook.
if [ "$$PKG_UPGRADE" != "1" ] && [ -x /etc/init.d/proxy-workbench-vpn ]; then
	exit 0
fi
if [ -x /usr/libexec/proxy-workbench-vpn/cleanup.sh ]; then
	/usr/libexec/proxy-workbench-vpn/cleanup.sh prerm
fi
exit 0
endef

define Package/luci-app-proxy-workbench/postrm
#!/bin/sh
[ -z "$$IPKG_INSTROOT" ] || exit 0
[ "$$PKG_UPGRADE" != "1" ] || exit 0
if [ -x /usr/libexec/proxy-workbench-vpn/cleanup.sh ]; then
	/usr/libexec/proxy-workbench-vpn/cleanup.sh postrm
else
	# opkg removes the helper before postrm and leaves empty directories.
	rm -rf /var/run/proxy-workbench-vpn /tmp/proxy-workbench-vpn
	rm -f /tmp/luci-indexcache*
	if [ -x /etc/init.d/rpcd ]; then
		/etc/init.d/rpcd reload >/dev/null 2>&1 || true
	fi
fi
rm -f /var/lock/procd_proxy-workbench-vpn.lock
# The links of an own server are secrets, so they go together with the package.
rm -f /etc/proxy-workbench-vpn/own-server /etc/proxy-workbench-vpn/about.json
rmdir /etc/proxy-workbench-vpn 2>/dev/null || true
# An update puts the new default settings beside the changed ones.
rm -f /etc/config/proxy_workbench_vpn-opkg /etc/config/proxy_workbench_vpn.apk-new
rmdir /usr/share/proxy-workbench-vpn/keys /usr/share/proxy-workbench-vpn \
	/usr/libexec/proxy-workbench-vpn /www/luci-static/resources/view/proxy-workbench \
	/usr/share/nftables.d/ruleset-post /usr/share/nftables.d/chain-pre/input /usr/share/nftables.d/chain-pre 2>/dev/null || true
exit 0
endef

define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)
	$(CP) ./files ./htdocs ./po $(PKG_BUILD_DIR)/
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/luci-app-proxy-workbench/install
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) $(PKG_BUILD_DIR)/files/etc/config/proxy_workbench_vpn $(1)/etc/config/proxy_workbench_vpn

	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/etc/init.d/proxy-workbench-vpn $(1)/etc/init.d/proxy-workbench-vpn

	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/usr/bin/proxy-workbench-vpn $(1)/usr/bin/proxy-workbench-vpn

	$(INSTALL_DIR) $(1)/usr/libexec/proxy-workbench-vpn
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/usr/libexec/proxy-workbench-vpn/verify-list.sh $(1)/usr/libexec/proxy-workbench-vpn/verify-list.sh
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/usr/libexec/proxy-workbench-vpn/config-gen.sh $(1)/usr/libexec/proxy-workbench-vpn/config-gen.sh
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/usr/libexec/proxy-workbench-vpn/firewall.sh $(1)/usr/libexec/proxy-workbench-vpn/firewall.sh
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/usr/libexec/proxy-workbench-vpn/cleanup.sh $(1)/usr/libexec/proxy-workbench-vpn/cleanup.sh

	$(INSTALL_DIR) $(1)/usr/share/proxy-workbench-vpn/keys
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/proxy-workbench-vpn/keys/primary.pem $(1)/usr/share/proxy-workbench-vpn/keys/primary.pem
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/proxy-workbench-vpn/keys/backup.pem $(1)/usr/share/proxy-workbench-vpn/keys/backup.pem

	$(INSTALL_DIR) $(1)/usr/share/luci/menu.d
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/luci/menu.d/luci-app-proxy-workbench.json $(1)/usr/share/luci/menu.d/luci-app-proxy-workbench.json

	$(INSTALL_DIR) $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/rpcd/acl.d/luci-app-proxy-workbench.json $(1)/usr/share/rpcd/acl.d/luci-app-proxy-workbench.json

	$(INSTALL_DIR) $(1)/usr/share/rpcd/ucode
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/rpcd/ucode/proxy_workbench.uc $(1)/usr/share/rpcd/ucode/proxy_workbench.uc

	$(INSTALL_DIR) $(1)/www/luci-static/resources/view/proxy-workbench
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/htdocs/luci-static/resources/view/proxy-workbench/vpn.js $(1)/www/luci-static/resources/view/proxy-workbench/vpn.js

	$(INSTALL_DIR) $(1)/usr/share/nftables.d/ruleset-post $(1)/usr/share/nftables.d/chain-pre/input
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/nftables.d/ruleset-post/30-proxy-workbench-vpn.nft $(1)/usr/share/nftables.d/ruleset-post/30-proxy-workbench-vpn.nft
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/usr/share/nftables.d/chain-pre/input/30-proxy-workbench-vpn.nft $(1)/usr/share/nftables.d/chain-pre/input/30-proxy-workbench-vpn.nft

	$(INSTALL_DIR) $(1)/usr/lib/lua/luci/i18n
	po2lmo $(PKG_BUILD_DIR)/po/ru/proxy-workbench.po $(1)/usr/lib/lua/luci/i18n/proxy-workbench.ru.lmo
	test -s $(1)/usr/lib/lua/luci/i18n/proxy-workbench.ru.lmo
endef

$(eval $(call BuildPackage,luci-app-proxy-workbench))
