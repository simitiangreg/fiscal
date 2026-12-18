#!/bin/zsh
# Run every vintage in vintages/manifest.csv (skips those with output). 4 parallel R jobs.
cd "$(dirname "$0")"
mkdir -p output/vintages logs
tail -n +2 vintages/manifest.csv | while IFS=, read v y q pv cm; do
  [ -s "output/vintages/$v.csv" ] && continue
  if [ "$cm" = "1" ]; then k=1; phi=NA; else k=0; phi=0; fi
  echo "$v $y $q $k $phi"
done | xargs -P 4 -L 1 sh -c 'Rscript run_hlw_us.R vintages/input_$0.xlsx "US input data" $1 $2 output/vintages/$0.csv $3 0 $4 > logs/$0.log 2>&1 && echo "done $0" || echo "FAILED $0"'
