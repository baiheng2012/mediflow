package com.mediflow.mr;

import java.io.IOException;

import org.apache.hadoop.conf.Configuration;
import org.apache.hadoop.fs.Path;
import org.apache.hadoop.io.IntWritable;
import org.apache.hadoop.io.LongWritable;
import org.apache.hadoop.io.Text;
import org.apache.hadoop.mapreduce.Job;
import org.apache.hadoop.mapreduce.Mapper;
import org.apache.hadoop.mapreduce.Reducer;
import org.apache.hadoop.mapreduce.lib.input.FileInputFormat;
import org.apache.hadoop.mapreduce.lib.output.FileOutputFormat;

/** Counts condition records per year from the raw Synthea conditions CSV (first column START = yyyy-mm-dd). */
public class ConditionsPerYear {

    /** Map: one CSV line in, (year, 1) out. Header and malformed lines are skipped. */
    public static class YearMapper extends Mapper<LongWritable, Text, Text, IntWritable> {
        private static final IntWritable ONE = new IntWritable(1);
        private final Text year = new Text();

        @Override
        protected void map(LongWritable offset, Text line, Context ctx) throws IOException, InterruptedException {
            String s = line.toString();
            if (s.length() < 4 || s.startsWith("START")) {
                return;                                   // header or too short
            }
            for (int i = 0; i < 4; i++) {
                if (!Character.isDigit(s.charAt(i))) {
                    return;                               // not a date
                }
            }
            year.set(s.substring(0, 4));
            ctx.write(year, ONE);
        }
    }

    /** Reduce (also used as the combiner): sum the counts of one year. Summing is associative, so a combiner is safe. */
    public static class SumReducer extends Reducer<Text, IntWritable, Text, IntWritable> {
        private final IntWritable total = new IntWritable();

        @Override
        protected void reduce(Text year, Iterable<IntWritable> counts, Context ctx) throws IOException, InterruptedException {
            int sum = 0;
            for (IntWritable c : counts) {
                sum += c.get();
            }
            total.set(sum);
            ctx.write(year, total);
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("usage: ConditionsPerYear <input dir> <output dir>");
            System.exit(2);
        }
        Job job = Job.getInstance(new Configuration(), "conditions-per-year");
        job.setJarByClass(ConditionsPerYear.class);
        job.setMapperClass(YearMapper.class);
        job.setCombinerClass(SumReducer.class);
        job.setReducerClass(SumReducer.class);
        job.setOutputKeyClass(Text.class);
        job.setOutputValueClass(IntWritable.class);
        FileInputFormat.addInputPath(job, new Path(args[0]));
        FileOutputFormat.setOutputPath(job, new Path(args[1]));   // must not exist yet
        System.exit(job.waitForCompletion(true) ? 0 : 1);
    }
}