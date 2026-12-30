# Fictional club practice data, base R only.
scores <- c("3", "+4.0", "012.4", "", "  ", "1,5", "<2", NA, "bad")
votes <- list(a=c("Y", "Y"), b=c(NA, ""), c=c("N", "Y"), d="?",
              e=c("N", NA), f=c("Y", "?"))
candidate <- list(a=c(2020L, 2020L), b=c(2019L, 2020L), c=integer(),
                  d=2021L, e=c(NA_integer_, 2018L))
bands <- data.frame(id=letters[1:6], eligible=c(19,20,20,21,30,30),
                    smallest=c(7,5,4,5,8,7),
                    approved=c(TRUE,TRUE,TRUE,FALSE,TRUE,NA),
                    complete=c(TRUE,TRUE,TRUE,TRUE,FALSE,TRUE))
units <- data.frame(id=letters[1:5], reference=c("m","m","s","s","m"),
                    observed=c("m","m","s","ms",NA),
                    verified=c(FALSE,TRUE,TRUE,TRUE,TRUE))
teamA <- c("a","b","b","c","d")
teamB <- c("a","b","b","g","h","i")
sessions <- data.frame(member=c("a","a","b",NA,"c","b","a","d"),
                       year=c(2019,2020,2019,2019,NA,2019,2020,2020),
                       linked=c(TRUE,TRUE,TRUE,FALSE,TRUE,TRUE,TRUE,FALSE))
