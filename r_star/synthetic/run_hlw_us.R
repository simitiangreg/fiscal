# Parameterised HLW (2023 model) US run. Usage:
#   Rscript run_hlw_us.R <input.xlsx> <sheet> <end_year> <end_quarter> <output.csv> [use_kappa=1] [run_se=0]
# Sources the NY Fed replication code unchanged; mirrors run.hlw.us.R settings.
args <- commandArgs(trailingOnly=TRUE)
input.file <- args[1]; input.sheet <- args[2]
sample.end <- c(as.integer(args[3]), as.integer(args[4]))
out.file   <- args[5]
use.kappa  <- if (length(args) >= 6) args[6] == "1" else TRUE
run.se     <- if (length(args) >= 7) args[7] == "1" else FALSE
fix.phi    <- if (length(args) >= 8 && args[8] != "NA") as.numeric(args[8]) else NA

code.dir <- "/Users/simitiangreg/Dropbox/Fiscal/r_star/HLW_2023_Replication_Code"
suppressPackageStartupMessages({library(tis); library(mFilter); library(nloptr); library(openxlsx)})
for (f in c("kalman.log.likelihood.R","kalman.states.R","kalman.standard.errors.R",
            "median.unbiased.estimator.stage1.R","median.unbiased.estimator.stage2.R",
            "kalman.states.wrapper.R","log.likelihood.wrapper.R","calculate.covariance.R",
            "run.hlw.estimation.R","unpack.parameters.stage1.R","unpack.parameters.stage2.R",
            "unpack.parameters.stage3.R","rstar.stage1.R","rstar.stage2.R","rstar.stage3.R",
            "utilities.R","format.output.R")) source(file.path(code.dir, f))

sample.start <- c(1961,1)
data.start   <- shiftQuarter(sample.start,-4)
a.r.constraint <- -0.0025; b.y.constraint <- 0.025
g.pot.start.index <- 1 + ti(shiftQuarter(sample.start,-3),'quarterly')-ti(data.start,'quarterly')
niter <- 5000
xi.00.stage1 <- xi.00.stage2 <- xi.00.stage3 <- NA
P.00.stage1 <- P.00.stage2 <- P.00.stage3 <- NA

kappa.inputs <- data.frame('name'=c('kappa2020Q2-Q4','kappa2021','kappa2022'),
                           'year'=c(2020,2021,2022), 'T.start'=NA, 'T.end'=NA,
                           'init'=1, 'lower.bound'=1, 'upper.bound'=Inf, 'theta.index'=NA, 't.stat.null'=1)
if (use.kappa) {
  for (k in 1:nrow(kappa.inputs)) {
    s <- c(kappa.inputs$year[k],1) - sample.start
    kappa.inputs$T.start[k] <- max(s[1]*4 + s[2] + 1, 0)
    e <- c(kappa.inputs$year[k],4) - sample.start
    kappa.inputs$T.end[k] <- max(e[1]*4 + e[2] + 1, 0)
    if (kappa.inputs$year[k]==2020) kappa.inputs$T.start[k] <- kappa.inputs$T.start[k] + 1
  }
  n.sample <- (sample.end[1]-sample.start[1])*4 + (sample.end[2]-sample.start[2]) + 1
  kappa.inputs <- kappa.inputs[kappa.inputs$T.start <= n.sample, ]   # drop kappa blocks beyond the sample
  kappa.inputs$T.end <- pmin(kappa.inputs$T.end, n.sample)
  if (nrow(kappa.inputs) == 0) { use.kappa <- FALSE; kappa.inputs <- NA }
} else kappa.inputs <- NA

us.data <- read.xlsx(input.file, sheet=input.sheet, na.strings=".", colNames=TRUE, detectDates=TRUE)
# trim to data.start .. sample.end
n.obs <- (sample.end[1]-data.start[1])*4 + (sample.end[2]-data.start[2]) + 1
us.data <- us.data[1:n.obs, ]
stopifnot(!any(is.na(us.data$gdp.log)))

log.output <- us.data$gdp.log; inflation <- us.data$inflation
nominal <- us.data$interest; real <- nominal - us.data$inflation.expectations
covid <- us.data$covid.ind

est <- run.hlw.estimation(log.output=log.output, inflation=inflation, real.interest.rate=real,
        nominal.interest.rate=nominal, covid.indicator=covid, a.r.constraint=a.r.constraint,
        b.y.constraint=b.y.constraint, g.pot.start.index=g.pot.start.index, use.kappa=use.kappa,
        kappa.inputs=kappa.inputs, fix.phi=fix.phi, xi.00.stage1=xi.00.stage1, xi.00.stage2=xi.00.stage2,
        xi.00.stage3=xi.00.stage3, P.00.stage1=P.00.stage1, P.00.stage2=P.00.stage2, P.00.stage3=P.00.stage3,
        run.se=run.se, sample.end=sample.end)
one.sided <- cbind(est$out.stage3$rstar.filtered, est$out.stage3$trend.filtered,
                   est$out.stage3$z.filtered, est$out.stage3$output.gap.filtered)
out <- format.output(country.estimation=est, one.sided.est.country=one.sided,
                     real.rate.country=real, start=sample.start, end=sample.end, run.se=run.se)
write.table(out, out.file, col.names=TRUE, quote=FALSE, row.names=FALSE, sep=',', na='')
cat("lambda.g", est$lambda.g, "lambda.z", est$lambda.z, "\n")
cat("theta stage3:", round(est$out.stage3$theta, 4), "\n")
