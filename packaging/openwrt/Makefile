# Run "make stage" in the checkout. The staged directory is an SDK package.
ifeq ($(strip $(TOPDIR)),)
PYTHON ?= python3
OUT ?=
TARGET_PYTHON ?=
SDK ?=
.PHONY: stage verify
stage:
	"$(PYTHON)" -B stage.py --out "$(OUT)" --target-python "$(TARGET_PYTHON)" --sdk "$(SDK)"
verify:
	"$(PYTHON)" -B stage.py --out "$(OUT)" --verify
else
include $(TOPDIR)/rules.mk
include ./version.mk

PKG_NAME:=proxy-workbench
PKG_RELEASE:=2
PKG_LICENSE:=MIT
PKG_LICENSE_FILES:=LICENSE

include $(INCLUDE_DIR)/package.mk

define Package/proxy-workbench
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Proxy Workbench CLI
  PKGARCH:=all
  DEPENDS:=+python3 +python3-sqlite3 +python3-cryptography +ca-bundle
endef

define Package/proxy-workbench-api
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Proxy Workbench local API service
  PKGARCH:=all
  DEPENDS:=+proxy-workbench +procd +uci
  USERID:=pwb:pwb
endef

define Package/proxy-workbench-api/description
  Optional loopback-only API under procd. Disabled in UCI by default.
endef

define Package/proxy-workbench-api/conffiles
/etc/config/proxy_workbench
endef

define Package/proxy-workbench/description
  Command-line Proxy Workbench for manual use. No automatic services.
endef

define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)
	$(CP) ./files ./LICENSE $(PKG_BUILD_DIR)/
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/proxy-workbench/install
	$(INSTALL_DIR) $(1)/usr/bin $(1)/usr/lib
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/usr/bin/proxy-workbench $(1)/usr/bin/
	$(CP) $(PKG_BUILD_DIR)/files/usr/lib/proxy-workbench $(1)/usr/lib/
endef

define Package/proxy-workbench-api/install
	$(INSTALL_DIR) $(1)/etc/init.d $(1)/etc/config
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/etc/init.d/proxy-workbench $(1)/etc/init.d/
	$(INSTALL_CONF) $(PKG_BUILD_DIR)/files/etc/config/proxy_workbench $(1)/etc/config/
endef

$(eval $(call BuildPackage,proxy-workbench))
$(eval $(call BuildPackage,proxy-workbench-api))
endif
