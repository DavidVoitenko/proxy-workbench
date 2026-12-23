// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"net/netip"
	"unsafe"

	"golang.org/x/sys/windows"
)

func ipv4(addr *windows.RawSockaddrInet) netip.Addr {
	if addr.Family != windows.AF_INET {
		return netip.Addr{}
	}
	return netip.AddrFrom4((*windows.RawSockaddrInet4)(unsafe.Pointer(addr)).Addr)
}

// Local routing data only. No DNS, TCP or HTTP probe by LocalSystem.
func readUplink(exit netip.Addr, tunnel uint64) uplink {
	var table *windows.MibIpForwardTable2
	if windows.GetIpForwardTable2(windows.AF_INET, &table) != nil || table == nil {
		return uplink{}
	}
	defer windows.FreeMibTable(unsafe.Pointer(table))
	var routes []externalRoute
	for _, r := range table.Rows() {
		if r.InterfaceLuid == tunnel || r.Loopback != 0 || r.ValidLifetime == 0 {
			continue
		}
		p := r.DestinationPrefix
		prefix := netip.PrefixFrom(ipv4(&p.Prefix), int(p.PrefixLength))
		if !prefix.Contains(exit) {
			continue
		}
		iface := windows.MibIpInterfaceRow{Family: windows.AF_INET, InterfaceLuid: r.InterfaceLuid}
		if windows.GetIpInterfaceEntry(&iface) != nil || iface.InterfaceIndex != r.InterfaceIndex {
			return uplink{}
		}
		if iface.Connected == 0 || (prefix.Bits() == 0 && iface.DisableDefaultRoutes != 0) {
			continue
		}
		routes = append(routes, externalRoute{r.InterfaceLuid, prefix, ipv4(&r.NextHop), uint64(r.Metric) + uint64(iface.Metric)})
	}
	return selectUplink(exit, tunnel, routes)
}
