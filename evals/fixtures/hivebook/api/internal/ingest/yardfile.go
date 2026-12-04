// Package ingest reads YDX, the yard exchange file the association's
// inspectors upload from the field tablets.
//
// YDX is line oriented. The first field is a record letter:
//
//	Y|<apiary code>|<yard name>|<export date, YYYYMMDD>
//	H|<hive tag>|<queen year>
//	V|<hive tag>|<visit time, RFC 3339>|<queen>|<brood>|<honey>|<total>|<mites>/<bees>|<cells>|<syrup dl>|<call>
//	Z|<count of H lines>|<count of V lines>
//
// Syrup is written in decilitres because the tablets have no decimal key.
// A file is rejected whole if its Z line does not match what was read.
package ingest

import (
	"bufio"
	"fmt"
	"io"
	"strconv"
	"strings"
	"time"

	"hivebook/internal/inspect"
)

// HiveLine is one H record.
type HiveLine struct {
	Tag       string
	QueenYear int
}

// YardFile is a parsed YDX export.
type YardFile struct {
	ApiaryCode string
	YardName   string
	ExportedOn time.Time
	Hives      []HiveLine
	Visits     []inspect.Inspection
}

// LineError carries the 1-based line a YDX file failed on.
type LineError struct {
	Line int
	Msg  string
}

func (e *LineError) Error() string {
	return fmt.Sprintf("ydx line %d: %s", e.Line, e.Msg)
}

const (
	fieldSep       = "|"
	visitFields    = 11
	queenCodeSeen  = "Q"
	queenCodeEggs  = "E"
	queenCodeNone  = "X"
	queenCodeCells = "S"
)

var queenCodes = map[string]inspect.QueenStatus{
	queenCodeSeen:  inspect.QueenSeen,
	queenCodeEggs:  inspect.QueenEggsOnly,
	queenCodeNone:  inspect.QueenAbsent,
	queenCodeCells: inspect.QueenCells,
}

// ParseYardFile reads one YDX export.
func ParseYardFile(r io.Reader) (*YardFile, error) {
	yf := &YardFile{}
	sc := bufio.NewScanner(r)
	lineNo := 0
	sawHeader, sawTrailer := false, false
	for sc.Scan() {
		lineNo++
		line := strings.TrimSpace(sc.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		if sawTrailer {
			return nil, &LineError{lineNo, "record after the Z line"}
		}
		parts := strings.Split(line, fieldSep)
		switch parts[0] {
		case "Y":
			if sawHeader || len(parts) != 4 {
				return nil, &LineError{lineNo, "bad or repeated Y line"}
			}
			on, err := time.Parse("20060102", parts[3])
			if err != nil {
				return nil, &LineError{lineNo, "export date is not YYYYMMDD"}
			}
			yf.ApiaryCode, yf.YardName, yf.ExportedOn = parts[1], parts[2], on
			sawHeader = true
		case "H":
			if !sawHeader || len(parts) != 3 {
				return nil, &LineError{lineNo, "H line needs a tag and a queen year"}
			}
			year, err := strconv.Atoi(parts[2])
			if err != nil || year < 2000 {
				return nil, &LineError{lineNo, "queen year is not a year"}
			}
			yf.Hives = append(yf.Hives, HiveLine{Tag: inspect.NormaliseTag(parts[1]), QueenYear: year})
		case "V":
			if !sawHeader {
				return nil, &LineError{lineNo, "V line before the Y line"}
			}
			visit, err := parseVisit(parts, yf.ApiaryCode)
			if err != nil {
				return nil, &LineError{lineNo, err.Error()}
			}
			yf.Visits = append(yf.Visits, visit)
		case "Z":
			if len(parts) != 3 {
				return nil, &LineError{lineNo, "Z line needs two counts"}
			}
			hives, errH := strconv.Atoi(parts[1])
			visits, errV := strconv.Atoi(parts[2])
			if errH != nil || errV != nil || hives != len(yf.Hives) || visits != len(yf.Visits) {
				return nil, &LineError{lineNo, fmt.Sprintf("Z line says %s hives and %s visits, read %d and %d",
					parts[1], parts[2], len(yf.Hives), len(yf.Visits))}
			}
			sawTrailer = true
		default:
			return nil, &LineError{lineNo, fmt.Sprintf("unknown record letter %q", parts[0])}
		}
	}
	if err := sc.Err(); err != nil {
		return nil, err
	}
	if !sawTrailer {
		return nil, &LineError{lineNo, "file ends without a Z line"}
	}
	return yf, nil
}

func parseVisit(parts []string, apiaryCode string) (inspect.Inspection, error) {
	var in inspect.Inspection
	if len(parts) != visitFields {
		return in, fmt.Errorf("V line has %d fields, wants %d", len(parts), visitFields)
	}
	at, err := time.Parse(time.RFC3339, parts[2])
	if err != nil {
		return in, fmt.Errorf("visit time %q is not RFC 3339", parts[2])
	}
	queen, ok := queenCodes[parts[3]]
	if !ok {
		return in, fmt.Errorf("queen code %q is not one of Q, E, X, S", parts[3])
	}
	counts := make([]int, 3)
	for i, raw := range parts[4:7] {
		if counts[i], err = strconv.Atoi(raw); err != nil {
			return in, fmt.Errorf("frame count %q is not a number", raw)
		}
	}
	mites, bees, found := strings.Cut(parts[7], "/")
	if !found {
		return in, fmt.Errorf("mite wash %q is not written mites/bees", parts[7])
	}
	if in.MitesCounted, err = strconv.Atoi(mites); err != nil {
		return in, fmt.Errorf("mite count %q is not a number", mites)
	}
	if in.BeesInSample, err = strconv.Atoi(bees); err != nil {
		return in, fmt.Errorf("sample size %q is not a number", bees)
	}
	if in.SwarmCells, err = strconv.Atoi(parts[8]); err != nil {
		return in, fmt.Errorf("swarm cell count %q is not a number", parts[8])
	}
	decilitres, err := strconv.Atoi(parts[9])
	if err != nil {
		return in, fmt.Errorf("syrup %q is not whole decilitres", parts[9])
	}
	in.HiveTag = inspect.NormaliseTag(parts[1])
	in.ApiaryCode = apiaryCode
	in.InspectedAt = at
	in.Queen = queen
	in.BroodFrames, in.HoneyFrames, in.TotalFrames = counts[0], counts[1], counts[2]
	in.SyrupLitres = float64(decilitres) / 10
	in.InspectorCall = strings.ToUpper(parts[10])
	return in, inspect.Validate(in)
}
