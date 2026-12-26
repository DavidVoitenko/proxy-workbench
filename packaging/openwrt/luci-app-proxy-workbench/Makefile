include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-proxy-workbench
PKG_VERSION?=4.6.0
PKG_RELEASE:=1
PKG_LICENSE:=AGPL-3.0-only
PKG_MAINTAINER:=Proxy Workbench

PKGARCH:=all
LUCI_TITLE:=LuCI support for Proxy Workbench one-button VPN
LUCI_DEPENDS:=+luci-base +ucode +ucode-mod-fs +ucode-mod-uci +ucode-mod-ubus +uclient-fetch +ca-bundle +openssl-util +nftables-json +firewall4 +procd +ip-full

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
endef

define Package/luci-app-proxy-workbench/prerm
#!/bin/sh
[ -z "$$IPKG_INSTROOT" ] || exit 0
if [ -x /usr/libexec/proxy-workbench-vpn/cleanup.sh ]; then
	/usr/libexec/proxy-workbench-vpn/cleanup.sh prerm
fi
exit 0
endef

define Package/luci-app-proxy-workbench/postrm
#!/bin/sh
[ -z "$$IPKG_INSTROOT" ] || exit 0
if [ -x /usr/libexec/proxy-workbench-vpn/cleanup.sh ]; then
	/usr/libexec/proxy-workbench-vpn/cleanup.sh postrm
fi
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

	if [ -x "$(STAGING_DIR_HOST)/bin/po2lmo" ]; then \
		$(INSTALL_DIR) $(1)/usr/lib/lua/luci/i18n; \
		$(STAGING_DIR_HOST)/bin/po2lmo $(PKG_BUILD_DIR)/po/ru/proxy-workbench.po $(1)/usr/lib/lua/luci/i18n/proxy-workbench.ru.lmo; \
	fi
endef

$(eval $(call BuildPackage,luci-app-proxy-workbench))
