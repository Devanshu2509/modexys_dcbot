import time
import functools
import logging
import psutil
import os
from datetime import datetime
from collections import defaultdict, deque

logger = logging.getLogger(__name__)

class PerformanceMonitor:
    """Monitor application performance and track metrics"""
    
    def __init__(self, max_records=1000):
        self.query_times = defaultdict(list)
        self.route_times = defaultdict(list)
        self.memory_usage = deque(maxlen=100)
        self.cpu_usage = deque(maxlen=100)
        self.max_records = max_records
        
    def track_query(self, query_name, execution_time, params=None):
        """Track database query performance"""
        self.query_times[query_name].append({
            'time': execution_time,
            'timestamp': datetime.now(),
            'params': params
        })
        
        # Keep only max_records
        if len(self.query_times[query_name]) > self.max_records:
            self.query_times[query_name] = self.query_times[query_name][-self.max_records:]
    
    def track_route(self, route_name, execution_time, status_code=200):
        """Track web route performance"""
        self.route_times[route_name].append({
            'time': execution_time,
            'timestamp': datetime.now(),
            'status_code': status_code
        })
        
        # Keep only max_records
        if len(self.route_times[route_name]) > self.max_records:
            self.route_times[route_name] = self.route_times[route_name][-self.max_records:]
    
    def track_system_metrics(self):
        """Track system resource usage"""
        try:
            # Memory usage
            memory = psutil.virtual_memory()
            process = psutil.Process(os.getpid())
            process_memory = process.memory_info()
            
            self.memory_usage.append({
                'timestamp': datetime.now(),
                'system_percent': memory.percent,
                'system_available': memory.available,
                'process_rss': process_memory.rss,
                'process_vms': process_memory.vms
            })
            
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=None)
            process_cpu = process.cpu_percent()
            
            self.cpu_usage.append({
                'timestamp': datetime.now(),
                'system_percent': cpu_percent,
                'process_percent': process_cpu
            })
            
        except Exception as e:
            logger.warning(f"Failed to track system metrics: {e}")
    
    def get_slow_queries(self, threshold=1.0):
        """Get queries slower than threshold"""
        slow_queries = {}
        
        for query_name, records in self.query_times.items():
            slow_records = [r for r in records if r['time'] > threshold]
            
            if slow_records:
                avg_time = sum(r['time'] for r in slow_records) / len(slow_records)
                max_time = max(r['time'] for r in slow_records)
                
                slow_queries[query_name] = {
                    'count': len(slow_records),
                    'avg_time': avg_time,
                    'max_time': max_time,
                    'recent': slow_records[-5:]  # Last 5 slow executions
                }
        
        return slow_queries
    
    def get_slow_routes(self, threshold=2.0):
        """Get routes slower than threshold"""
        slow_routes = {}
        
        for route_name, records in self.route_times.items():
            slow_records = [r for r in records if r['time'] > threshold]
            
            if slow_records:
                avg_time = sum(r['time'] for r in slow_records) / len(slow_records)
                max_time = max(r['time'] for r in slow_records)
                
                slow_routes[route_name] = {
                    'count': len(slow_records),
                    'avg_time': avg_time,
                    'max_time': max_time,
                    'recent': slow_records[-5:]
                }
        
        return slow_routes
    
    def get_performance_summary(self):
        """Get overall performance summary"""
        summary = {
            'queries': {
                'total_tracked': sum(len(records) for records in self.query_times.values()),
                'unique_queries': len(self.query_times),
                'avg_time': 0,
                'slow_queries': len(self.get_slow_queries(1.0))
            },
            'routes': {
                'total_tracked': sum(len(records) for records in self.route_times.values()),
                'unique_routes': len(self.route_times),
                'avg_time': 0,
                'slow_routes': len(self.get_slow_routes(2.0))
            },
            'system': {
                'memory_samples': len(self.memory_usage),
                'cpu_samples': len(self.cpu_usage),
                'current_memory': 0,
                'current_cpu': 0
            }
        }
        
        # Calculate averages
        all_query_times = [r['time'] for records in self.query_times.values() for r in records]
        if all_query_times:
            summary['queries']['avg_time'] = sum(all_query_times) / len(all_query_times)
        
        all_route_times = [r['time'] for records in self.route_times.values() for r in records]
        if all_route_times:
            summary['routes']['avg_time'] = sum(all_route_times) / len(all_route_times)
        
        # Current system stats
        if self.memory_usage:
            summary['system']['current_memory'] = self.memory_usage[-1]['system_percent']
        if self.cpu_usage:
            summary['system']['current_cpu'] = self.cpu_usage[-1]['system_percent']
        
        return summary

# Global performance monitor instance
performance_monitor = PerformanceMonitor()

def monitor_query_performance(func):
    """Decorator to monitor database query performance"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        function_name = f"{func.__module__}.{func.__name__}"
        
        try:
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            # Track the query
            performance_monitor.track_query(function_name, execution_time)
            
            # Log slow queries
            if execution_time > 1.0:
                logger.warning(f"SLOW QUERY: {function_name} took {execution_time:.2f}s")
            elif execution_time > 0.5:
                logger.info(f"Query: {function_name} took {execution_time:.2f}s")
            
            return result
            
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"QUERY ERROR in {function_name} after {execution_time:.2f}s: {e}")
            raise
    
    return wrapper

def monitor_route_performance(func):
    """Decorator to monitor web route performance"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        route_name = func.__name__
        
        try:
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            # Track the route
            performance_monitor.track_route(route_name, execution_time)
            
            # Log slow routes
            if execution_time > 3.0:
                logger.warning(f"SLOW ROUTE: {route_name} took {execution_time:.2f}s")
            elif execution_time > 1.0:
                logger.info(f"Route: {route_name} took {execution_time:.2f}s")
            
            return result
            
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"ROUTE ERROR in {route_name} after {execution_time:.2f}s: {e}")
            raise
    
    return wrapper

def start_system_monitoring():
    """Start background system monitoring"""
    import threading
    
    def monitor_system():
        while True:
            try:
                performance_monitor.track_system_metrics()
                time.sleep(30)  # Monitor every 30 seconds
            except Exception as e:
                logger.error(f"System monitoring error: {e}")
                time.sleep(60)  # Wait longer on error
    
    # Start monitoring in background thread
    monitor_thread = threading.Thread(target=monitor_system, daemon=True)
    monitor_thread.start()
    logger.info("Started system performance monitoring")

def get_performance_report():
    """Generate a detailed performance report"""
    summary = performance_monitor.get_performance_summary()
    slow_queries = performance_monitor.get_slow_queries(1.0)
    slow_routes = performance_monitor.get_slow_routes(2.0)
    
    report = {
        'timestamp': datetime.now().isoformat(),
        'summary': summary,
        'slow_queries': slow_queries,
        'slow_routes': slow_routes,
        'recommendations': []
    }
    
    # Add recommendations based on findings
    if slow_queries:
        report['recommendations'].append({
            'type': 'database',
            'message': f"Found {len(slow_queries)} slow queries. Consider optimizing with indexes or query restructuring."
        })
    
    if slow_routes:
        report['recommendations'].append({
            'type': 'web',
            'message': f"Found {len(slow_routes)} slow routes. Consider caching or background processing."
        })
    
    if summary['system']['current_memory'] > 80:
        report['recommendations'].append({
            'type': 'memory',
            'message': "High memory usage detected. Consider optimizing memory-intensive operations."
        })
    
    if summary['system']['current_cpu'] > 80:
        report['recommendations'].append({
            'type': 'cpu',
            'message': "High CPU usage detected. Consider optimizing CPU-intensive operations."
        })
    
    return report

# Context manager for monitoring code blocks
class PerformanceContext:
    """Context manager for monitoring specific code blocks"""
    
    def __init__(self, operation_name):
        self.operation_name = operation_name
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        execution_time = time.time() - self.start_time
        
        if exc_type is None:
            # Success
            performance_monitor.track_query(self.operation_name, execution_time)
            if execution_time > 1.0:
                logger.warning(f"SLOW OPERATION: {self.operation_name} took {execution_time:.2f}s")
        else:
            # Error
            logger.error(f"ERROR in {self.operation_name} after {execution_time:.2f}s: {exc_val}")

# Helper function to log performance stats
def log_performance_stats():
    """Log current performance statistics"""
    summary = performance_monitor.get_performance_summary()
    
    logger.info("📊 Performance Statistics:")
    logger.info(f"   Queries: {summary['queries']['total_tracked']} total, "
                f"avg {summary['queries']['avg_time']:.2f}s, "
                f"{summary['queries']['slow_queries']} slow")
    logger.info(f"   Routes: {summary['routes']['total_tracked']} total, "
                f"avg {summary['routes']['avg_time']:.2f}s, "
                f"{summary['routes']['slow_routes']} slow")
    logger.info(f"   System: {summary['system']['current_memory']:.1f}% memory, "
                f"{summary['system']['current_cpu']:.1f}% CPU")

if __name__ == "__main__":
    # Example usage
    print("Performance Monitor Test")
    
    # Start monitoring
    start_system_monitoring()
    
    # Simulate some operations
    with PerformanceContext("test_operation"):
        time.sleep(0.1)
    
    # Test decorators
    @monitor_query_performance
    def test_query():
        time.sleep(0.05)
        return "query result"
    
    @monitor_route_performance
    def test_route():
        time.sleep(0.1)
        return "route result"
    
    # Run tests
    test_query()
    test_route()
    
    # Get report
    import json
    report = get_performance_report()
    print(json.dumps(report, indent=2, default=str)) 