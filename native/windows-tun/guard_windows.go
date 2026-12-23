// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"net/netip"
	"time"

	"github.com/tailscale/wf"
	"golang.org/x/sys/windows"
)

const guardName = "Proxy Workbench personal tunnel"

func guardID(n byte) windows.GUID {
	return windows.GUID{Data1: 0x9fe5f78b, Data2: 0x891c, Data3: 0x4384, Data4: [8]byte{0xad, 0x56, 0x8a, 0xe6, 0x54, 0x46, 0x5d, n}}
}

var providerID = wf.ProviderID(guardID(1))
var sublayerID = wf.SublayerID(guardID(2))

func filter(n byte, layer wf.LayerID, action wf.Action, weight uint64, conditions ...*wf.Match) *wf.Rule {
	return &wf.Rule{ID: wf.RuleID(guardID(n)), Name: guardName, Provider: providerID, ProviderData: []byte(guardTag), Sublayer: sublayerID, Layer: layer, Weight: weight, Action: action, Conditions: conditions}
}

// The persistent part has no permits. Both IP families fail closed on
// loss of the dynamic session, including loss of the service process.
func blocks() []*wf.Rule {
	var rules []*wf.Rule
	for i, layer := range []wf.LayerID{wf.LayerOutboundTransportV4, wf.LayerOutboundTransportV6} {
		r := filter(byte(3+i), layer, wf.ActionBlock, 1, &wf.Match{Field: wf.FieldFlags, Op: wf.MatchTypeFlagsNoneSet, Value: wf.ConditionFlagIsLoopback})
		r.Persistent = true
		rules = append(rules, r)
	}
	return rules
}

// Transport sees the endpoint but not the image. Authorize new connects
// to this tuple separately at ALE. Soft permits respect other sublayers.
func sessionRules(target netip.AddrPort, app string, luid, external uint64) ([]*wf.Rule, error) {
	if !target.IsValid() || !public(target.Addr().String()) || target.Port() == 0 || app == "" || luid == 0 || external == 0 || external == luid {
		return nil, refused
	}
	endpoint := []*wf.Match{
		{Field: wf.FieldIPProtocol, Op: wf.MatchTypeEqual, Value: wf.IPProtoTCP},
		{Field: wf.FieldIPRemoteAddress, Op: wf.MatchTypeEqual, Value: target.Addr()},
		{Field: wf.FieldIPRemotePort, Op: wf.MatchTypeEqual, Value: target.Port()},
	}
	tunnel := &wf.Match{Field: wf.FieldIPLocalInterface, Op: wf.MatchTypeEqual, Value: luid}
	uplink := &wf.Match{Field: wf.FieldIPLocalInterface, Op: wf.MatchTypeEqual, Value: external}
	image := &wf.Match{Field: wf.FieldALEAppID, Op: wf.MatchTypeEqual, Value: app}
	return []*wf.Rule{
		filter(5, wf.LayerALEAuthConnectV4, wf.ActionBlock, 1, endpoint...),
		filter(6, wf.LayerALEAuthConnectV4, wf.ActionPermit, 2, append(endpoint, image)...),
		filter(7, wf.LayerOutboundTransportV4, wf.ActionPermit, 2, append(endpoint, uplink)...),
		filter(8, wf.LayerOutboundTransportV4, wf.ActionPermit, 3, tunnel),
		filter(9, wf.LayerOutboundTransportV6, wf.ActionPermit, 3, tunnel),
	}, nil
}

func openEngine(dynamic bool) (*wf.Session, error) {
	return wf.New(&wf.Options{Name: guardName, Dynamic: dynamic, TransactionStartTimeout: 3 * time.Second})
}

func owned(s *wf.Session) ([]byte, error) {
	providers, err := s.Providers()
	if err != nil {
		return nil, err
	}
	for _, p := range providers {
		if p.ID != providerID {
			continue
		}
		if !p.Persistent || p.Disabled || p.ServiceName != "" || !knownRegistration(p.Data) || p.Name != guardName {
			return nil, refused
		}
		layers, err := s.Sublayers(providerID)
		if err != nil || len(layers) != 1 {
			return nil, refused
		}
		sl := layers[0]
		if sl.ID != sublayerID || sl.Provider != providerID || !sl.Persistent || string(sl.ProviderData) != guardTag || sl.Name != guardName {
			return nil, refused
		}
		return p.Data, nil
	}
	return nil, nil
}

// Verify continuity before even running the core's syntax check. Keep
// DPAPI calls out of the write transaction and recheck the exact receipt
// before making any changes.
func prepareGuard(start guardStart) (guardPlan, error) {
	s, err := openEngine(false)
	if err != nil {
		return guardPlan{}, err
	}
	defer s.Close()
	previous, err := owned(s)
	if err != nil {
		return guardPlan{}, err
	}
	next, err := start.registration(previous, guardDPAPI)
	return guardPlan{previous: previous, next: next}, err
}

// Read and replace in a single transaction, never toggle off and on.
// If any object is missing, still in use, or cannot be recreated, abort.
// Deleting the sublayer/provider fails if other filters still reference them.
func setGuard(plan guardPlan) error {
	s, err := openEngine(false)
	if err != nil {
		return err
	}
	defer s.Close()
	tx, err := s.BeginTransaction()
	if err != nil {
		return err
	}
	defer tx.Abort()
	if err = replaceGuard(s, plan); err != nil {
		return err
	}
	return tx.Commit()
}

// The caller owns the transaction. The native test applies the same steps
// and aborts, so the engine checks every object without filtering a packet.
func replaceGuard(s *wf.Session, plan guardPlan) error {
	previous, err := owned(s)
	if err != nil {
		return err
	}
	if !plan.accepts(previous) {
		return refused
	}
	if previous != nil {
		for _, r := range blocks() {
			if err = s.DeleteRule(r.ID); err != nil {
				return err
			}
		}
		// A restart also requires exclusive use of this sublayer.
		// An unexpected permit or lingering session must abort the restart.
		if err = s.DeleteSublayer(sublayerID); err != nil {
			return err
		}
		if err = s.DeleteProvider(providerID); err != nil {
			return err
		}
	}
	if !plan.release {
		p := &wf.Provider{ID: providerID, Name: guardName, Persistent: true, Data: plan.next}
		if err = s.AddProvider(p); err != nil {
			return err
		}
		sl := &wf.Sublayer{ID: sublayerID, Name: guardName, Provider: providerID, ProviderData: []byte(guardTag), Weight: 0xfff0, Persistent: true}
		if err = s.AddSublayer(sl); err != nil {
			return err
		}
		return addRules(s, blocks())
	}
	return nil
}

func addRules(s *wf.Session, rules []*wf.Rule) error {
	for _, r := range rules {
		if err := s.AddRule(r); err != nil {
			return err
		}
	}
	return nil
}

func releaseGuard() error { return setGuard(guardPlan{release: true}) }

func allowTunnel(target netip.AddrPort, app string, luid, external uint64) (func() error, error) {
	rules, err := sessionRules(target, app, luid, external)
	if err != nil {
		return nil, err
	}
	s, err := openEngine(true)
	if err != nil {
		return nil, err
	}
	keep := false
	defer func() {
		if !keep {
			s.Close()
		}
	}()
	tx, err := s.BeginTransaction()
	if err != nil {
		return nil, err
	}
	defer tx.Abort()
	if err = addRules(s, rules); err != nil {
		return nil, err
	}
	if err = tx.Commit(); err != nil {
		return nil, err
	}
	keep = true
	return s.Close, nil
}
