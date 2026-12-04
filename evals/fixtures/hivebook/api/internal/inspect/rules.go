// Package inspect holds the rules a hive inspection is judged by.
//
// Thresholds follow the Marlowe Vale Beekeepers' Association field card,
// 2024 revision: mites are counted per 100 bees from an alcohol wash of a
// half-cup sample (about 300 bees), and a colony is treated when the count
// crosses the seasonal line.
package inspect

import (
	"errors"
	"fmt"
	"math"
	"time"
)

// QueenStatus is what the inspector saw of the queen.
type QueenStatus string

const (
	QueenSeen     QueenStatus = "seen"
	QueenEggsOnly QueenStatus = "eggs_only"
	QueenAbsent   QueenStatus = "absent"
	QueenCells    QueenStatus = "supersedure_cells"
)

// ValidQueenStatus reports whether s is one of the four card values.
func ValidQueenStatus(s QueenStatus) bool {
	switch s {
	case QueenSeen, QueenEggsOnly, QueenAbsent, QueenCells:
		return true
	}
	return false
}

// Inspection is one visit to one hive.
type Inspection struct {
	HiveTag       string
	ApiaryCode    string
	InspectedAt   time.Time
	Queen         QueenStatus
	BroodFrames   int
	HoneyFrames   int
	TotalFrames   int
	MitesCounted  int
	BeesInSample  int
	SwarmCells    int
	SyrupLitres   float64
	InspectorCall string
}

// ErrSampleTooSmall is returned when a mite wash has too few bees to trust.
var ErrSampleTooSmall = errors.New("inspect: mite wash needs at least 200 bees")

const (
	minWashSample       = 200
	springMiteLine      = 2.0
	lateSummerMiteLine  = 3.0
	crowdedBroodShare   = 0.7
	winterStoresFrames  = 8
	maxSwarmRisk        = 10
	sampleReferenceSize = 100.0
)

// MitesPer100 normalises a wash count to mites per 100 bees.
func MitesPer100(mitesCounted, beesInSample int) (float64, error) {
	if beesInSample < minWashSample {
		return 0, ErrSampleTooSmall
	}
	rate := float64(mitesCounted) / float64(beesInSample) * sampleReferenceSize
	return math.Round(rate*10) / 10, nil
}

// miteLine is the treatment threshold for the month of the inspection. The
// association card uses the lower line until the summer flow ends.
func miteLine(at time.Time) float64 {
	if at.Month() >= time.August && at.Month() <= time.October {
		return lateSummerMiteLine
	}
	return springMiteLine
}

// NeedsTreatment reports whether the colony is over the seasonal mite line.
func NeedsTreatment(in Inspection) (bool, error) {
	rate, err := MitesPer100(in.MitesCounted, in.BeesInSample)
	if err != nil {
		return false, err
	}
	return rate >= miteLine(in.InspectedAt), nil
}

// SwarmRisk scores 0-10 how likely the colony is to swarm before the next
// visit: queen cells count most, then a crowded brood nest, then the month.
func SwarmRisk(in Inspection) int {
	if in.TotalFrames == 0 {
		return 0
	}
	risk := 0
	if in.SwarmCells > 0 {
		risk += 4 + min(in.SwarmCells, 3)
	}
	if float64(in.BroodFrames)/float64(in.TotalFrames) >= crowdedBroodShare {
		risk += 2
	}
	if m := in.InspectedAt.Month(); m == time.May || m == time.June {
		risk++
	}
	return min(risk, maxSwarmRisk)
}

// QueenRight is false when there is no laying queen and no sign of one.
func QueenRight(in Inspection) bool {
	return in.Queen == QueenSeen || in.Queen == QueenEggsOnly
}

// WinterReady checks stores going into the cold months.
func WinterReady(in Inspection) bool {
	return in.HoneyFrames >= winterStoresFrames && QueenRight(in)
}

// Advice is the line printed on the inspector's hive card.
func Advice(in Inspection) (string, error) {
	treat, err := NeedsTreatment(in)
	if err != nil {
		return "", err
	}
	switch {
	case !QueenRight(in):
		return fmt.Sprintf("hive %s: queenless, unite or requeen within 7 days", in.HiveTag), nil
	case treat:
		return fmt.Sprintf("hive %s: over the mite line, start oxalic treatment", in.HiveTag), nil
	case SwarmRisk(in) >= 6:
		return fmt.Sprintf("hive %s: swarm risk %d, split or add a super", in.HiveTag, SwarmRisk(in)), nil
	}
	return fmt.Sprintf("hive %s: no action", in.HiveTag), nil
}

// Validate rejects a visit the card could not have produced.
func Validate(in Inspection) error {
	switch {
	case in.HiveTag == "":
		return errors.New("inspect: hive tag is required")
	case !ValidQueenStatus(in.Queen):
		return fmt.Errorf("inspect: unknown queen status %q", in.Queen)
	case in.BroodFrames < 0 || in.HoneyFrames < 0 || in.SwarmCells < 0 || in.MitesCounted < 0:
		return errors.New("inspect: counts cannot be negative")
	case in.TotalFrames < in.BroodFrames+in.HoneyFrames:
		return fmt.Errorf("inspect: %d brood + %d honey frames exceed the %d in the box",
			in.BroodFrames, in.HoneyFrames, in.TotalFrames)
	case in.SyrupLitres < 0 || in.SyrupLitres > 20:
		return errors.New("inspect: syrup fed must be between 0 and 20 litres")
	}
	return nil
}
